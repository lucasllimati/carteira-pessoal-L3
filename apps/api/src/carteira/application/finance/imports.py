"""Importação de extrato OFX numa conta de Finanças, com prévia e sem duplicar.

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
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.ofx.parser import (
    OfxFileError,
    OfxStatement,
    OfxTransaction,
    parse_ofx,
)
from carteira.adapters.persistence.finance import NewTransaction
from carteira.adapters.persistence.models import FinanceAccountRow, FinanceImportRow
from carteira.application.finance.accounts import account_mac
from carteira.application.finance.categorize import rules, unlink_groups
from carteira.application.finance.context import (
    DESCRIPTION,
    LAST4,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import MAX_TRANSACTIONS
from carteira.application.imports import clean_file_name
from carteira.application.limits import require_room
from carteira.domain.errors import DomainError
from carteira.domain.finance.rules import pick
from carteira.domain.finance.text import normalize

_MIN_DIGITS = 4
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


def _parse(content: bytes) -> OfxStatement:
    try:
        return parse_ofx(content)
    except OfxFileError:
        raise UnreadableStatementError(
            "Não deu para ler o arquivo. Exporte o extrato em OFX pelo app ou site do banco."
        ) from None


def _keys(fin: Finance, items: Sequence[OfxTransaction]) -> list[str]:
    """Chave de cada linha. FITID repetido no mesmo arquivo (há banco que reutiliza)
    ganha a ordem da repetição a partir da segunda: nenhum lançamento some calado."""
    seen: Counter[tuple[str, str, str]] = Counter()
    fitids: Counter[str] = Counter()
    keys: list[str] = []
    for item in items:
        if item.fitid:
            fitids[item.fitid] += 1
            suffix = "" if fitids[item.fitid] == 1 else f"|{fitids[item.fitid]}"
            keys.append(fin.mac("finance-dedupe", f"ofx|fitid|{item.fitid}{suffix}"))
            continue
        natural = (item.posted.isoformat(), str(item.amount), normalize(item.description))
        seen[natural] += 1
        keys.append(fin.mac("finance-dedupe", "ofx|" + "|".join(natural) + f"|{seen[natural]}"))
    return keys


def _account_or_raise(fin: Finance, account_id: uuid.UUID) -> FinanceAccountRow:
    row = fin.repo.account(fin.user_id, account_id)
    if row is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    return row


def _plan(fin: Finance, account: FinanceAccountRow, statement: OfxStatement) -> _Plan:
    keys = _keys(fin, statement.transactions)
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


def preview(fin: Finance, account_id: uuid.UUID, content: bytes) -> ImportPreview:
    statement = _parse(content)
    account = _account_or_raise(fin, account_id)
    plan = _plan(fin, account, statement)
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
    )


def import_statement(
    fin: Finance, account_id: uuid.UUID, file_name: str, content: bytes
) -> ImportResult:
    statement = _parse(content)
    fin.repo.lock_user(fin.user_id)
    account = _account_or_raise(fin, account_id)
    sha = hashlib.sha256(content).hexdigest()
    read = len(statement.transactions)
    if fin.repo.import_by_hash(fin.user_id, account_id, sha) is not None:
        return ImportResult(None, read, 0, read, 0, already_imported=True, errors=statement.errors)
    mismatch, _ = _number_owner(fin, account, statement)
    if mismatch:
        raise FinanceConflictError("Este extrato é de outra conta. Escolha a conta certa.")
    if statement.currency not in {None, account.currency}:
        raise FinanceConflictError("A moeda do extrato é diferente da moeda da conta.")
    if not statement.transactions:
        raise UnreadableStatementError("Nenhum lançamento válido no extrato.")
    plan = _plan(fin, account, statement)
    new = [
        NewTransaction(
            account_id=account.id,
            posted_on=item.posted,
            amount=item.amount,
            description=fin.seal(DESCRIPTION, item.description or item.kind or "Lançamento"),
            dedupe_key=key,
            origin="ofx",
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
    fin.audit.record(
        fin.user_id, "finance.import", f"extrato OFX: {len(inserted)} lançamento(s) novo(s)"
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
    fin.audit.record(fin.user_id, "finance.import_undone", "extrato OFX desfeito")
