"""Importação de extrato (OFX ou planilha CSV/XLSX) numa conta de Finanças, com prévia e
sem duplicar.

- OFX de conta (STMTRS) só em conta; OFX de cartão (CCSTMTRS) só em cartão.
- Planilha: as colunas vêm do pedido, das lembradas na conta ou de um modelo pronto pelo
  cabeçalho (Nubank); sem nenhuma, a prévia devolve o cabeçalho e algumas linhas para a
  pessoa escolher. As colunas usadas ficam lembradas na conta.

- Chave de cada linha: o FITID do banco quando existe; senão data, valor, descrição e a
  ordem da repetição no arquivo (duas compras iguais no mesmo dia não viram uma). Vira
  HMAC da pessoa (um dump não confirma palpites de valor e descrição).
- O mesmo arquivo de novo responde "já importado"; outro arquivo com o mesmo período só
  traz o que falta.
- Número da conta: o primeiro OFX grava o HMAC e os 4 últimos dígitos; um arquivo de
  outra conta é recusado (a prévia avisa e sugere a conta certa).
- Moeda do arquivo diferente da conta: recusado.
- Categorias pelas regras da pessoa; o saldo que o banco informa fica para conferência.
"""

import hashlib
import re
import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.finance_table.parser import (
    Table,
    TableFileError,
    TableMapping,
    apply_mapping,
    guess_mapping,
    read_table,
)
from carteira.adapters.connectors.ofx.parser import (
    OfxFileError,
    OfxStatement,
    OfxTransaction,
    parse_ofx,
)
from carteira.adapters.persistence.finance import NewTransaction
from carteira.adapters.persistence.models import FinanceAccountRow, FinanceImportRow
from carteira.application.finance.accounts import InvalidFinanceInputError, account_mac
from carteira.application.finance.categorize import rules, unlink_groups
from carteira.application.finance.context import (
    DESCRIPTION,
    LAST4,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import MAX_TRANSACTIONS
from carteira.application.holdings import looks_like_account
from carteira.application.imports import clean_file_name
from carteira.application.limits import require_room
from carteira.domain.errors import DomainError
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.rules import pick
from carteira.domain.finance.text import normalize

_MIN_DIGITS = 4
_SAMPLE_ROWS = 5
_SNIFF = 4096
# 3 dígitos ou mais, mesmo com separadores (CPF 123.456.789-00, conta 12.345-6).
_DIGITS = re.compile(r"\d(?:[\s./-]?\d){2,}")


def safe_file_name(raw: str) -> str:
    """Nome do arquivo sem sequências de 3 dígitos ou mais (com ou sem separadores):
    bancos põem o número da conta ou o CPF no nome (ex.: `NU_12345678_01NOV.ofx`), e ele
    fica em claro na lista."""
    return _DIGITS.sub("****", clean_file_name(raw))


class UnreadableStatementError(DomainError):
    """O arquivo não é um OFX legível."""


@dataclass(frozen=True, slots=True)
class PreviewRow:
    posted_on: date
    amount: Decimal
    description: str
    category_id: uuid.UUID | None
    duplicate: bool


@dataclass(frozen=True, slots=True)
class ImportPreview:
    rows: list[PreviewRow]
    errors: list[ParseError]
    already_imported: bool
    other_account_id: uuid.UUID | None  # o arquivo é desta outra conta da pessoa
    account_mismatch: bool  # o arquivo é de outra conta (talvez não cadastrada)
    currency_mismatch: bool
    bank_balance: Decimal | None
    bank_balance_date: date | None
    kind_mismatch: bool = False  # fatura de cartão em conta, ou extrato de conta em cartão
    mapping: TableMapping | None = None  # planilha: as colunas usadas
    origin: str = "ofx"
    headers: list[str] = field(default_factory=list)  # planilha: para trocar as colunas
    sample: list[list[str]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ImportResult:
    import_id: uuid.UUID | None
    read: int
    inserted: int
    duplicates: int
    categorized: int
    already_imported: bool
    errors: list[ParseError]


@dataclass(frozen=True, slots=True)
class _Plan:
    statement: OfxStatement
    keys: list[str]
    known: set[str]
    categories: list[uuid.UUID | None]


class MappingNeededError(DomainError):
    """Planilha sem colunas escolhidas: a prévia mostra o cabeçalho para a pessoa mapear."""

    def __init__(self, table: Table) -> None:
        super().__init__("Escolha as colunas da planilha (data, descrição e valor).")
        self.headers = table.headers
        self.sample = table.rows[:_SAMPLE_ROWS]


@dataclass(frozen=True, slots=True)
class _Source:
    statement: OfxStatement
    origin: str  # "ofx" ou "table"
    mapping: TableMapping | None = None
    table: Table | None = None  # planilha: cabeçalho e linhas (para trocar as colunas)


_UNREADABLE = (
    "Não deu para ler o arquivo. Exporte o extrato em OFX, CSV ou Excel pelo app ou site do banco."
)


def _parse(content: bytes, account: FinanceAccountRow, mapping: TableMapping | None) -> _Source:
    if b"<OFX>" in content[:_SNIFF].upper():
        try:
            return _Source(parse_ofx(content), "ofx")
        except OfxFileError:
            raise UnreadableStatementError(_UNREADABLE) from None
    try:
        table = read_table(content)
    except TableFileError:
        raise UnreadableStatementError(_UNREADABLE) from None
    if mapping is not None and any(looks_like_account(name) for name in mapping.columns()):
        raise InvalidFinanceInputError(
            "Uma coluna escolhida parece um número de conta: escolha as colunas do cabeçalho."
        )
    # O pedido manda; senão as colunas lembradas na conta e, se não servirem para este
    # arquivo, o modelo pronto pelo cabeçalho.
    candidates = [mapping] if mapping else [_remembered(account), guess_mapping(table.headers)]
    for chosen in candidates:
        if chosen is None:
            continue
        try:
            items, errors = apply_mapping(table, chosen)
        except TableFileError:
            continue
        statement = OfxStatement(transactions=items, errors=errors)
        return _Source(statement, "table", chosen, table)
    raise MappingNeededError(table)


def _remembered(account: FinanceAccountRow) -> TableMapping | None:
    if not account.table_mapping:
        return None
    try:
        return TableMapping(**account.table_mapping)  # type: ignore[arg-type]
    except TypeError:
        return None


def _kind_mismatch(account: FinanceAccountRow, source: _Source) -> bool:
    if source.origin != "ofx":
        return False
    card = account.kind == AccountKind.CREDIT_CARD.value
    return (source.statement.kind == "card") != card


def _keys(fin: Finance, items: Sequence[OfxTransaction], origin: str = "ofx") -> list[str]:
    """Chave de cada linha. FITID repetido no mesmo arquivo (há banco que reutiliza)
    ganha a ordem da repetição a partir da segunda: nenhum lançamento some calado."""
    seen: Counter[tuple[str, str, str]] = Counter()
    fitids: Counter[str] = Counter()
    keys: list[str] = []
    for item in items:
        if item.fitid:
            fitids[item.fitid] += 1
            suffix = "" if fitids[item.fitid] == 1 else f"|{fitids[item.fitid]}"
            keys.append(fin.mac("finance-dedupe", f"{origin}|fitid|{item.fitid}{suffix}"))
            continue
        natural = (item.posted.isoformat(), str(item.amount), normalize(item.description))
        seen[natural] += 1
        keys.append(
            fin.mac("finance-dedupe", f"{origin}|" + "|".join(natural) + f"|{seen[natural]}")
        )
    return keys


def _account_or_raise(fin: Finance, account_id: uuid.UUID) -> FinanceAccountRow:
    row = fin.repo.account(fin.user_id, account_id)
    if row is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    return row


def _plan(
    fin: Finance, account: FinanceAccountRow, statement: OfxStatement, origin: str = "ofx"
) -> _Plan:
    keys = _keys(fin, statement.transactions, origin)
    known = fin.repo.existing_keys(fin.user_id, account.id, keys)
    current = rules(fin)
    categories = []
    for item in statement.transactions:
        rule = pick(current, normalize(item.description), account.id, item.amount)
        categories.append(rule.category_id if rule else None)
    return _Plan(statement, keys, known, categories)


def _number_owner(
    fin: Finance, account: FinanceAccountRow, statement: OfxStatement
) -> tuple[bool, uuid.UUID | None]:
    """(é de outra conta, qual conta da pessoa tem esse número)."""
    if not statement.account_number or not any(ch.isdigit() for ch in statement.account_number):
        return False, None
    try:
        mac = account_mac(fin, statement.account_number)
    except DomainError:
        return False, None
    owner = fin.repo.account_by_mac(fin.user_id, mac)
    if owner is not None and owner.id != account.id:
        return True, owner.id
    return account.number_mac is not None and account.number_mac != mac, None


def preview(
    fin: Finance, account_id: uuid.UUID, content: bytes, mapping: TableMapping | None = None
) -> ImportPreview:
    account = _account_or_raise(fin, account_id)
    source = _parse(content, account, mapping)
    statement = source.statement
    plan = _plan(fin, account, statement, source.origin)
    mismatch, other = _number_owner(fin, account, statement)
    sha = hashlib.sha256(content).hexdigest()
    return ImportPreview(
        rows=[
            PreviewRow(item.posted, item.amount, item.description, category, key in plan.known)
            for item, key, category in zip(
                statement.transactions, plan.keys, plan.categories, strict=True
            )
        ],
        errors=statement.errors,
        already_imported=fin.repo.import_by_hash(fin.user_id, account_id, sha) is not None,
        other_account_id=other,
        account_mismatch=mismatch,
        currency_mismatch=statement.currency not in {None, account.currency},
        bank_balance=statement.balance,
        bank_balance_date=statement.balance_date,
        kind_mismatch=_kind_mismatch(account, source),
        mapping=source.mapping,
        origin=source.origin,
        headers=source.table.headers if source.table else [],
        sample=source.table.rows[:_SAMPLE_ROWS] if source.table else [],
    )


def import_statement(
    fin: Finance,
    account_id: uuid.UUID,
    file_name: str,
    content: bytes,
    mapping: TableMapping | None = None,
) -> ImportResult:
    fin.repo.lock_user(fin.user_id)
    account = _account_or_raise(fin, account_id)
    source = _parse(content, account, mapping)
    statement = source.statement
    sha = hashlib.sha256(content).hexdigest()
    read = len(statement.transactions)
    if fin.repo.import_by_hash(fin.user_id, account_id, sha) is not None:
        return ImportResult(None, read, 0, read, 0, already_imported=True, errors=statement.errors)
    if _kind_mismatch(account, source):
        raise FinanceConflictError(
            "Fatura de cartão vai numa conta do tipo cartão, e extrato de conta numa conta."
        )
    mismatch, _ = _number_owner(fin, account, statement)
    if mismatch:
        raise FinanceConflictError("Este extrato é de outra conta. Escolha a conta certa.")
    if statement.currency not in {None, account.currency}:
        raise FinanceConflictError("A moeda do extrato é diferente da moeda da conta.")
    if not statement.transactions:
        raise UnreadableStatementError("Nenhum lançamento válido no extrato.")
    plan = _plan(fin, account, statement, source.origin)
    new = [
        NewTransaction(
            account_id=account.id,
            posted_on=item.posted,
            amount=item.amount,
            description=fin.seal(DESCRIPTION, item.description or item.kind or "Lançamento"),
            dedupe_key=key,
            origin=source.origin,
            category_id=category,
            category_source="rule" if category else None,
        )
        for item, key, category in zip(
            statement.transactions, plan.keys, plan.categories, strict=True
        )
        if key not in plan.known
    ]
    require_room(fin.repo.count_transactions(fin.user_id), len(new), MAX_TRANSACTIONS)
    row = fin.repo.add_import(
        FinanceImportRow(
            user_id=fin.user_id,
            account_id=account.id,
            file_name=safe_file_name(file_name),
            file_sha256=sha,
            rows_read=read,
            rows_inserted=0,
        )
    )
    inserted = fin.repo.add_transactions(fin.user_id, row.id, new)
    row.rows_inserted = len(inserted)
    row.saved_number_mac = _remember_account(fin, account, statement)
    if source.mapping is not None:
        account.table_mapping = asdict(source.mapping)  # lembrar as colunas desta conta
    label = "extrato OFX" if source.origin == "ofx" else "planilha"
    fin.audit.record(
        fin.user_id, "finance.import", f"{label}: {len(inserted)} lançamento(s) novo(s)"
    )
    categorized = sum(1 for item in new if item.category_id is not None)
    return ImportResult(
        row.id,
        read,
        len(inserted),
        read - len(inserted),
        categorized,
        already_imported=False,
        errors=statement.errors,
    )


def _remember_account(
    fin: Finance, account: FinanceAccountRow, statement: OfxStatement
) -> str | None:
    """Primeiro OFX: guarda o número (HMAC e 4 últimos); saldo do banco mais recente.
    Devolve o HMAC que gravou (desfazer esta importação o esquece, se ainda for ele)."""
    number = statement.account_number
    saved = None
    if account.number_mac is None and number and sum(ch.isdigit() for ch in number) >= _MIN_DIGITS:
        try:
            account.number_mac = account_mac(fin, number)
            digits = "".join(ch for ch in number if ch.isdigit())
            account.number_last4 = fin.seal(LAST4, digits[-4:])
            saved = account.number_mac
        except DomainError:
            pass
    if statement.balance is not None and (
        account.bank_balance_date is None
        or (statement.balance_date or date.min) >= account.bank_balance_date
    ):
        account.bank_balance = statement.balance
        account.bank_balance_date = statement.balance_date
    return saved


def list_imports(fin: Finance) -> list[FinanceImportRow]:
    return list(fin.repo.imports(fin.user_id))


def undo_import(fin: Finance, import_id: uuid.UUID) -> None:
    """Os lançamentos da importação saem; as transferências ligadas a eles se desfazem (o
    outro lado volta às regras); o número da conta que ela gravou é esquecido."""
    fin.repo.lock_user(fin.user_id)
    found = next((row for row in fin.repo.imports(fin.user_id) if row.id == import_id), None)
    if found is None:
        raise FinanceNotFoundError("Importação não encontrada.")
    groups = {
        row.transfer_id
        for row in fin.repo.transactions_where(fin.user_id, import_id=import_id)
        if row.transfer_id is not None
    }
    unlink_groups(fin, groups)
    if found.saved_number_mac is not None:
        account = fin.repo.account(fin.user_id, found.account_id)
        # Só se a conta ainda tiver o número que esta importação gravou (a pessoa pode ter
        # trocado ou outro extrato pode ter gravado outro depois).
        if account is not None and account.number_mac == found.saved_number_mac:
            account.number_mac = account.number_last4 = None
    fin.repo.delete_import(fin.user_id, import_id)
    fin.audit.record(fin.user_id, "finance.import_undone", "importação desfeita")
