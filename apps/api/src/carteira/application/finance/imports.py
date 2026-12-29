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
- Categorias pelas regras da pessoa e, sem regra, a que ela sempre usa ali (`automatic.py`).
- Planilha da própria pessoa: a categoria, a subcategoria, a loja e a parcela da linha valem
  antes das regras. O que já está no app não entra de novo: ganha o que faltava (`_complete`).
- O mesmo gasto vindo de outro tipo de arquivo (OFX e planilha), no mesmo dia e valor, também
  fica de fora.
- O saldo que o banco informa fica para conferência.
- Linha que um recorrente já lançou (mesma conta e sentido, valor até 10% diferente, até 7
  dias da data): a prévia avisa e a importação a deixa de fora, para não entrar em dobro;
  `skip_recurring=False` importa mesmo assim. Um lançamento do recorrente cobre uma linha
  só (no lote também, entre os arquivos).
"""

import hashlib
import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, replace
from datetime import date, timedelta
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
from carteira.adapters.persistence.finance import NewTransaction, PostedEntry
from carteira.adapters.persistence.models import FinanceAccountRow, FinanceImportRow
from carteira.application.finance.accounts import InvalidFinanceInputError, account_mac
from carteira.application.finance.automatic import usual_categories
from carteira.application.finance.broker_credits import arrange_new
from carteira.application.finance.categorize import rules, unlink_groups
from carteira.application.finance.context import (
    DESCRIPTION,
    LAST4,
    TITLE,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.named_categories import (
    Missing,
    category_finder,
    create_missing,
    kind_of,
    missing_named,
)
from carteira.application.finance.settlement import cover_installments
from carteira.application.finance.splits import split_new
from carteira.application.finance.transactions import (
    MAX_DESCRIPTION,
    MAX_TRANSACTIONS,
    currencies,
    refuse_if_closed,
    refuse_if_reimbursed,
    refuse_if_shared,
)
from carteira.application.holdings import looks_like_account
from carteira.application.imports import safe_file_name
from carteira.application.limits import require_room
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import MAX_INSTALLMENTS, read_installment
from carteira.domain.finance.recurring import MATCH_DAYS, Dated, match_posted
from carteira.domain.finance.rules import pick
from carteira.domain.finance.text import normalize
from carteira.domain.finance.transfers import MAX_DAYS, Movement, suggest_transfers
from carteira.domain.finance.typed import (
    INSTALLMENT_DAYS,
    Entry,
    later_installment,
    same_purchase,
)

_MIN_DIGITS = 4
_FROM_FILES = ("ofx", "table", "bank")
_SAMPLE_ROWS = 5
_SNIFF = 4096


class UnreadableStatementError(DomainError):
    """O arquivo não é um OFX legível."""


@dataclass(frozen=True, slots=True)
class RecurringMatch:
    """O lançamento que já está no app (de um recorrente ou digitado) e que esta linha do
    extrato parece ser."""

    description: str
    posted_on: date
    amount: Decimal  # o do lançamento do recorrente: pode diferir até 10% do da linha
    transaction_id: uuid.UUID  # só para o lote não usar o mesmo lançamento duas vezes


@dataclass(frozen=True, slots=True)
class PreviewRow:
    posted_on: date
    amount: Decimal
    description: str
    category_id: uuid.UUID | None
    duplicate: bool
    # Lote: parece o outro lado de um movimento entre duas contas da pessoa.
    transfer: bool = False
    # Parece o lançamento que um recorrente já criou (a importação o deixa de fora).
    recurring: RecurringMatch | None = None
    automatic: bool = False  # a categoria é a que a pessoa sempre usa ali
    category_name: str = ""  # planilha: a que a linha traz e a pessoa ainda não tem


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
    # Para o lote: chaves das linhas e HMAC do número da conta do arquivo (não saem na API).
    keys: list[str] = field(default_factory=list)
    number_mac: str | None = None
    # Planilha: as categorias e subcategorias ("Casa / Luz") que a pessoa ainda não tem.
    new_categories: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ImportResult:
    import_id: uuid.UUID | None
    read: int
    inserted: int
    duplicates: int
    categorized: int
    already_imported: bool
    errors: list[ParseError]
    recurring_skipped: int = 0  # linhas que um recorrente já lançou e ficaram de fora
    automatic: int = 0  # com a categoria que a pessoa sempre usa ali
    completed: int = 0  # planilha: já estavam no app e ganharam categoria, nome ou parcela


@dataclass(frozen=True, slots=True)
class _Label:
    """O que a linha vai ter além de data, valor e texto."""

    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    source: str | None = None
    title: str | None = None
    tags: tuple[str, ...] = ()
    reconciled: bool = False


@dataclass(frozen=True, slots=True)
class _Plan:
    statement: OfxStatement
    keys: list[str]
    known: set[str]
    labels: list[_Label]
    origin: str = "ofx"
    history: bool = False  # planilha da própria pessoa, com categoria ou loja


class MappingNeededError(DomainError):
    """Planilha sem colunas escolhidas: a prévia mostra o cabeçalho para a pessoa mapear."""

    def __init__(self, table: Table) -> None:
        super().__init__("Escolha as colunas da planilha (data, descrição e valor).")
        self.headers = table.headers
        self.sample = table.rows[:_SAMPLE_ROWS]


@dataclass(frozen=True, slots=True)
class _Source:
    statement: OfxStatement
    origin: str  # "ofx", "table" ou "bank" (Open Finance)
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
    if source.origin == "table":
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


def _missing(fin: Finance, items: Sequence[OfxTransaction], *, card: bool) -> list[Missing]:
    return missing_named(fin, [(kind_of(item.amount, card=card), item) for item in items])


def _plan(fin: Finance, account: FinanceAccountRow, source: _Source) -> _Plan:
    statement = source.statement
    keys = _keys(fin, statement.transactions, source.origin)
    known = fin.repo.existing_keys(fin.user_id, account.id, keys)
    current = rules(fin)
    card = account.kind == AccountKind.CREDIT_CARD.value
    named = category_finder(fin)
    days = [item.posted for item in statement.transactions]
    usual = usual_categories(fin, max(days)) if days else None
    labels = []
    for item in statement.transactions:
        text = normalize(item.description)
        rule = pick(current, text, account.id, item.amount)
        # A escolha da pessoa na planilha, depois a regra, depois o costume.
        category, subcategory = named(kind_of(item.amount, card=card), item)
        origin = "manual" if category else None
        if category is None and rule is not None:
            category, subcategory, origin = rule.category_id, rule.subcategory_id, "rule"
        elif category is None and usual is not None and (found := usual(text, item.amount)):
            (category, subcategory), origin = found, "auto"
        labels.append(
            _Label(
                category,
                subcategory,
                origin,
                item.title or (rule.title if rule else None),
                rule.tags if rule else (),
                reconciled=rule is not None and rule.reconciled,
            )
        )
    history = source.mapping is not None and source.mapping.is_history
    return _Plan(statement, keys, known, labels, source.origin, history)


def _recurring_matches(
    fin: Finance,
    account: FinanceAccountRow,
    statement: OfxStatement,
    plan: _Plan,
    claimed: set[uuid.UUID],
) -> dict[int, RecurringMatch]:
    """Posição da linha → o lançamento que um recorrente já criou e que ela parece ser.
    Só entram linhas novas (as que já existem pela chave não contam) e lançamentos ainda
    sem par: o que `claimed` já tem (outro arquivo do lote) e o que uma linha importada
    antes já cobre ficam de fora."""
    fresh = [i for i, key in enumerate(plan.keys) if key not in plan.known]
    if not fresh:
        return {}
    days = [statement.transactions[i].posted for i in fresh]
    span = timedelta(days=MATCH_DAYS)
    start, end = min(days) - span, max(days) + span
    posted = [
        entry
        for entry in fin.repo.posted_by_recurring(fin.user_id, account.id, start=start, end=end)
        if entry.id not in claimed
    ]
    if not posted:
        return {}
    # Uma linha já importada cobre o lançamento a até 7 dias dele, e o lançamento está a até
    # 7 dias das linhas do arquivo: por isso o intervalo das já importadas é maior.
    settled = fin.repo.statement_lines(fin.user_id, account.id, start=start - span, end=end + span)
    pairs = match_posted(
        [Dated(statement.transactions[i].posted, statement.transactions[i].amount) for i in fresh],
        [Dated(entry.posted_on, entry.amount) for entry in posted],
        [Dated(day, amount) for day, amount in settled],
    )
    return {
        fresh[line]: RecurringMatch(
            fin.open(DESCRIPTION, posted[entry].description),
            posted[entry].posted_on,
            posted[entry].amount,
            posted[entry].id,
        )
        for line, entry in pairs.items()
    }


def _typed(
    fin: Finance,
    account: FinanceAccountRow,
    days: Sequence[date],
    back: int,
    plan: _Plan | None = None,
) -> tuple[list[PostedEntry], list[Entry]]:
    """Os digitados da conta perto do arquivo, com o texto e a parcela já lidos. Com `plan`,
    também os que vieram de outro tipo de arquivo: o OFX do banco e a planilha da pessoa trazem
    a mesma compra com chaves diferentes."""
    origins = [] if plan is None else [o for o in _FROM_FILES if o != plan.origin]
    # O banco (Open Finance) pode trocar o id de uma compra: a antiga, que não veio mais, casa.
    if plan is not None and (plan.history or plan.origin == "bank"):
        origins = list(_FROM_FILES)
    rows = fin.repo.typed_entries(
        fin.user_id,
        account.id,
        start=min(days) - timedelta(days=back),
        end=max(days) + timedelta(days=INSTALLMENT_DAYS),
        origins=origins,
        not_keys=plan.keys if plan else (),
    )
    return rows, [_entry(fin, row) for row in rows]


def _entry(fin: Finance, row: PostedEntry) -> Entry:
    """No que veio do banco, "05/10" no fim já é a parcela, como na linha do arquivo."""
    found = read_installment(fin.open(DESCRIPTION, row.description))
    from_file = row.origin != "manual"
    installment = (found.number, found.total) if found and (found.explicit or from_file) else None
    return Entry(row.posted_on, row.amount, installment, exact_day=from_file)


def _line_entry(item: OfxTransaction) -> Entry:
    """Na linha do banco, "05/10" no fim já basta: o digitado diz se é mesmo parcela."""
    found = read_installment(item.description)
    return Entry(item.posted, item.amount, (found.number, found.total) if found else None)


def _typed_matches(
    fin: Finance,
    account: FinanceAccountRow,
    plan: _Plan,
    lines: Sequence[int],
    claimed: set[uuid.UUID],
) -> dict[int, RecurringMatch]:
    """Posição da linha → o lançamento que já é ela (compra ou parcela)."""
    if not lines:
        return {}
    items = [plan.statement.transactions[i] for i in lines]
    days = [item.posted for item in items]
    rows, typed = _typed(fin, account, days, INSTALLMENT_DAYS, plan)
    free = [j for j, row in enumerate(rows) if row.id not in claimed]
    if not free:
        return {}
    pairs = same_purchase([_line_entry(item) for item in items], [typed[j] for j in free])
    return {
        lines[line]: RecurringMatch(
            fin.open(DESCRIPTION, rows[free[j]].description),
            rows[free[j]].posted_on,
            rows[free[j]].amount,
            rows[free[j]].id,
        )
        for line, j in pairs.items()
    }


def _same_text(
    fin: Finance,
    account: FinanceAccountRow,
    statement: OfxStatement,
    found: Mapping[int, RecurringMatch],
) -> None:
    """A parcela digitada ganha o texto do banco (o nome da pessoa fica): sem isso, a
    projeção contaria a compra duas vezes, uma por texto."""
    items = statement.transactions
    if not items or account.kind != AccountKind.CREDIT_CARD.value:
        return
    pairs = {line: match.transaction_id for line, match in found.items()}
    back = MAX_INSTALLMENTS * 31 + INSTALLMENT_DAYS
    rows, typed = _typed(fin, account, [item.posted for item in items], back)
    free = [j for j, row in enumerate(rows) if row.id not in set(pairs.values())]
    later = later_installment([_line_entry(item) for item in items], [typed[j] for j in free])
    pairs |= {line: rows[free[j]].id for line, j in later.items()}
    for line, transaction_id in pairs.items():
        bank = read_installment(items[line].description)
        row = fin.repo.transaction(fin.user_id, transaction_id)
        if bank is None or row is None:
            continue
        mine = read_installment(fin.open(DESCRIPTION, row.description))
        if mine is None or not mine.explicit or mine.base == bank.base:
            continue
        if row.title is None:
            row.title = fin.seal(TITLE, mine.base.capitalize())
        text = f"{bank.base[: MAX_DESCRIPTION - 20]} PARCELA {mine.number}/{mine.total}"
        row.description = fin.seal(DESCRIPTION, text)


def _already_there(
    fin: Finance,
    account: FinanceAccountRow,
    statement: OfxStatement,
    plan: _Plan,
    claimed: set[uuid.UUID],
) -> dict[int, RecurringMatch]:
    """As linhas novas que já estão no app: de um recorrente ou digitadas."""
    found = _recurring_matches(fin, account, statement, plan, claimed)
    rest = [i for i, key in enumerate(plan.keys) if key not in plan.known and i not in found]
    return found | _typed_matches(fin, account, plan, rest, claimed)


def _complete(fin: Finance, plan: _Plan, found: Mapping[int, RecurringMatch]) -> int:
    """A planilha da pessoa completa o que já está no app: categoria (se a de lá não foi
    escolhida à mão), subcategoria e nome. Quantos ganharam algo."""
    if not plan.history:
        return 0
    rows = {
        row.id: row
        for row in fin.repo.transactions_by_ids(
            fin.user_id, {match.transaction_id for match in found.values()}
        )
    }
    done = 0
    for line, match in found.items():
        label, row = plan.labels[line], rows[match.transaction_id]
        changed = False
        if label.source == "manual" and row.transfer_id is None and row.category_source != "manual":
            fin.repo.set_category(fin.user_id, [row.id], label.category_id, "manual")
            changed = True
        if (
            label.subcategory_id is not None
            and row.subcategory_id is None
            and row.category_id == label.category_id
        ):
            row.subcategory_id = label.subcategory_id
            changed = True
        if label.title and row.title is None:
            row.title = fin.seal(TITLE, label.title)
            changed = True
        done += changed
    return done


def _file_mac(fin: Finance, statement: OfxStatement) -> str | None:
    """HMAC do número de conta que veio no arquivo, se houver um utilizável."""
    if not statement.account_number or not any(ch.isdigit() for ch in statement.account_number):
        return None
    try:
        return account_mac(fin, statement.account_number)
    except DomainError:
        return None


def _number_owner(
    fin: Finance, account: FinanceAccountRow, statement: OfxStatement
) -> tuple[bool, uuid.UUID | None]:
    """(é de outra conta, qual conta da pessoa tem esse número)."""
    mac = _file_mac(fin, statement)
    if mac is None:
        return False, None
    owner = fin.repo.account_by_mac(fin.user_id, mac)
    if owner is not None and owner.id != account.id:
        return True, owner.id
    return account.number_mac is not None and account.number_mac != mac, None


def preview(
    fin: Finance,
    account_id: uuid.UUID,
    content: bytes,
    mapping: TableMapping | None = None,
    *,
    claimed: set[uuid.UUID] | None = None,
    earlier: set[str] | None = None,
) -> ImportPreview:
    """`claimed` e `earlier` são do lote: os lançamentos de recorrente que um arquivo anterior
    já cobre e as chaves das linhas que os arquivos anteriores já trazem (contam como repetidas)."""
    account = _account_or_raise(fin, account_id)
    source = _parse(content, account, mapping)
    statement = source.statement
    plan = _plan(fin, account, source)
    plan.known.update(earlier or ())
    card = account.kind == AccountKind.CREDIT_CARD.value
    missing = _missing(fin, statement.transactions, card=card)
    found = _already_there(fin, account, statement, plan, claimed or set())
    mismatch, other = _number_owner(fin, account, statement)
    sha = hashlib.sha256(content).hexdigest()
    return ImportPreview(
        rows=[
            PreviewRow(
                item.posted,
                item.amount,
                item.description,
                label.category_id,
                key in plan.known,
                recurring=found.get(line),
                automatic=label.source == "auto",
                category_name=item.category if label.source != "manual" else "",
            )
            for line, (item, key, label) in enumerate(
                zip(statement.transactions, plan.keys, plan.labels, strict=True)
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
        keys=plan.keys,
        new_categories=[item.label for item in missing],
        # Só um número que a importação guardaria (o mesmo mínimo de dígitos).
        number_mac=_file_mac(fin, statement)
        if sum(ch.isdigit() for ch in statement.account_number or "") >= _MIN_DIGITS
        else None,
    )


def import_statement(
    fin: Finance,
    account_id: uuid.UUID,
    file_name: str,
    content: bytes,
    mapping: TableMapping | None = None,
    *,
    skip_recurring: bool = True,
    create_categories: bool = False,
    claimed: set[uuid.UUID] | None = None,
    left_out: set[str] | None = None,
) -> ImportResult:
    """`create_categories`: cria as que a planilha traz e a pessoa não tem. No lote, `claimed`
    são os lançamentos de recorrente que os arquivos anteriores já cobrem e `left_out` as chaves
    (da conta) das linhas que eles deixaram de fora: não foram gravadas, mas se o mesmo pagamento
    vier de novo é a mesma linha, não outra."""
    fin.repo.lock_user(fin.user_id)
    account = _account_or_raise(fin, account_id)
    source = _parse(content, account, mapping)
    statement = source.statement
    sha = hashlib.sha256(content).hexdigest()
    read = len(statement.transactions)
    if fin.repo.import_by_hash(fin.user_id, account_id, sha) is not None:
        return ImportResult(None, read, 0, read, 0, already_imported=True, errors=statement.errors)
    return _store(
        fin,
        account,
        source,
        (file_name, sha),
        skip_recurring=skip_recurring,
        create_categories=create_categories,
        claimed=claimed,
        left_out=left_out,
    )


def import_from_bank(
    fin: Finance, account_id: uuid.UUID, name: str, statement: OfxStatement
) -> ImportResult:
    """O extrato que veio pelo Open Finance, com as mesmas regras do arquivo. Sem linha nova,
    só o saldo do banco muda: não fica uma importação vazia por dia."""
    account = _account_or_raise(fin, account_id)
    source = _Source(statement, "bank")
    keys = _keys(fin, statement.transactions, "bank")
    known = fin.repo.existing_keys(fin.user_id, account.id, keys)
    _follow_bank(fin, account, dict(zip(keys, statement.transactions, strict=True)))
    if known.issuperset(keys):
        _remember_account(fin, account, statement)
        return ImportResult(None, len(keys), 0, len(keys), 0, already_imported=False, errors=[])
    # A mesma leitura depois de desfazer é outra importação.
    sha = hashlib.sha256(f"bank|{uuid.uuid4()}".encode()).hexdigest()
    return _store(fin, account, source, (name, sha), skip_recurring=True)


def _follow_bank(
    fin: Finance, account: FinanceAccountRow, items: Mapping[str, OfxTransaction]
) -> None:
    """A compra pendente pode ser confirmada com outro valor ou dia: o lançamento acompanha,
    menos em mês fechado ou quando a pessoa já ligou ou dividiu aquele valor."""
    for row in fin.repo.transactions_by_keys(fin.user_id, account.id, list(items)):
        item = items[row.dedupe_key]
        if (row.posted_on, row.amount) == (item.posted, item.amount):
            continue
        try:
            refuse_if_closed(fin, row.posted_on, item.posted)
            if row.amount != item.amount:
                refuse_if_reimbursed(fin, [row.id], "mudar o valor")
                refuse_if_shared([row], "mudar o valor")
        except FinanceConflictError:
            continue
        tied = row.transfer_id is not None or fin.repo.parts(fin.user_id, [row.id]).get(row.id)
        if row.amount != item.amount and tied:
            continue
        row.posted_on, row.amount = item.posted, item.amount


def _store(
    fin: Finance,
    account: FinanceAccountRow,
    source: _Source,
    file: tuple[str, str],
    *,
    skip_recurring: bool,
    create_categories: bool = False,
    claimed: set[uuid.UUID] | None = None,
    left_out: set[str] | None = None,
) -> ImportResult:
    """Confere e grava o extrato já lido. `file`: o nome e o SHA-256."""
    statement = source.statement
    read = len(statement.transactions)
    file_name, sha = file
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
    if create_categories:
        card = account.kind == AccountKind.CREDIT_CARD.value
        create_missing(fin, _missing(fin, statement.transactions, card=card))
    plan = _plan(fin, account, source)
    plan.known.update(left_out or ())
    # Linhas que um recorrente já lançou: ficam de fora (só se a pessoa não pediu o contrário).
    found = (
        _already_there(fin, account, statement, plan, claimed or set()) if skip_recurring else {}
    )
    new = [
        NewTransaction(
            account_id=account.id,
            posted_on=item.posted,
            amount=item.amount,
            description=fin.seal(DESCRIPTION, item.description or item.kind or "Lançamento"),
            dedupe_key=key,
            origin=source.origin,
            category_id=label.category_id,
            category_source=label.source,
            subcategory_id=label.subcategory_id,
            title=fin.seal(TITLE, label.title) if label.title else None,
            tags=label.tags,
            reconciled=label.reconciled,
        )
        for line, (item, key, label) in enumerate(
            zip(statement.transactions, plan.keys, plan.labels, strict=True)
        )
        if key not in plan.known and line not in found
    ]
    if source.origin == "bank" and not new:
        _same_text(fin, account, statement, found)
        _remember_account(fin, account, statement)
        return ImportResult(
            None,
            read,
            0,
            read - len(found),
            0,
            already_imported=False,
            errors=[],
            recurring_skipped=len(found),
        )
    require_room(fin.repo.count_transactions(fin.user_id), len(new), MAX_TRANSACTIONS)
    row = fin.repo.add_import(
        FinanceImportRow(
            user_id=fin.user_id,
            account_id=account.id,
            file_name=safe_file_name(file_name),
            file_sha256=sha,
            rows_read=read,
            rows_inserted=0,
            bank_balance=statement.balance,
            bank_balance_date=statement.balance_date,
        )
    )
    completed = _complete(fin, plan, found)
    _same_text(fin, account, statement, found)
    inserted = fin.repo.add_transactions(fin.user_id, row.id, new)
    row.rows_inserted = len(inserted)
    cover_installments(fin)
    split_new(fin, inserted)
    organized = arrange_new(fin, inserted)
    row.saved_number_mac = _remember_account(fin, account, statement)
    if source.mapping is not None:
        account.table_mapping = asdict(source.mapping)  # lembrar as colunas desta conta
    label = {"ofx": "extrato OFX", "bank": "Open Finance"}.get(source.origin, "planilha")
    left = f", {len(found)} de fora (já lançado)" if found else ""
    added = len(inserted)
    fin.audit.record(
        fin.user_id,
        "finance.import",
        f"{label}: {plural.count(added, 'lançamento')} {plural.pick(added, 'novo', 'novos')}{left}",
    )
    categorized = organized + sum(1 for item in new if item.category_id is not None)
    if claimed is not None:
        claimed.update(match.transaction_id for match in found.values())
    if left_out is not None:
        left_out.update(plan.keys[line] for line in found)
    return ImportResult(
        row.id,
        read,
        len(inserted),
        read - len(inserted) - len(found),
        categorized,
        already_imported=False,
        errors=statement.errors,
        recurring_skipped=len(found),
        automatic=organized + sum(1 for item in new if item.category_source == "auto"),
        completed=completed,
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


def _balance_after(
    fin: Finance, gone: FinanceImportRow
) -> tuple[FinanceAccountRow, Decimal | None, date | None] | None:
    """O saldo do banco que a conta deve mostrar sem a importação `gone`: o mais recente
    das que sobram. Só mexe se o saldo atual é o que ela trouxe (importações antigas, sem
    o saldo guardado, não mudam nada)."""
    account = fin.repo.account(fin.user_id, gone.account_id)
    if (
        account is None
        or gone.bank_balance is None
        or account.bank_balance != gone.bank_balance
        or account.bank_balance_date != gone.bank_balance_date
    ):
        return None
    left = [
        row
        for row in fin.repo.imports(fin.user_id)
        if row.id != gone.id and row.account_id == gone.account_id and row.bank_balance is not None
    ]
    if not left:
        return account, None, None
    latest = max(left, key=lambda r: (r.bank_balance_date or date.min, r.created_at))
    return account, latest.bank_balance, latest.bank_balance_date


def undo_import(fin: Finance, import_id: uuid.UUID) -> None:
    """Os lançamentos da importação saem; as transferências ligadas a eles se desfazem (o
    outro lado volta às regras); o número da conta que ela gravou é esquecido."""
    fin.repo.lock_user(fin.user_id)
    found = next((row for row in fin.repo.imports(fin.user_id) if row.id == import_id), None)
    if found is None:
        raise FinanceNotFoundError("Importação não encontrada.")
    if any(link.account_id == found.account_id for link in fin.repo.bank_links(fin.user_id)):
        origins = {
            item.origin for item in fin.repo.transactions_where(fin.user_id, import_id=import_id)
        }
        if "bank" in origins:
            raise FinanceConflictError(
                "Desligue esta conta do Open Finance antes: ligada, ela traria tudo de novo."
            )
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
    restore = _balance_after(fin, found)
    fin.repo.delete_import(fin.user_id, import_id)
    if restore is not None:
        account_row, balance, day = restore
        account_row.bank_balance, account_row.bank_balance_date = balance, day
    fin.audit.record(fin.user_id, "finance.import_undone", "importação desfeita")


# --- Lote de arquivos ---------------------------------------------------------------

MAX_BATCH_FILES = 20
# O teto de bytes não limita o trabalho (20 planilhas compactas): as linhas do lote, sim.
MAX_BATCH_ROWS = 20_000


@dataclass(frozen=True, slots=True)
class BatchFile:
    name: str
    content: bytes
    account_id: uuid.UUID | None = None  # escolhida pela pessoa; None = descobrir


@dataclass(frozen=True, slots=True)
class BatchPreview:
    account_id: uuid.UUID
    detected: bool  # a conta veio do número que está no arquivo
    preview: ImportPreview | None = None
    needs_mapping: bool = False  # planilha de formato novo: importar sozinha
    error: str | None = None


@dataclass(frozen=True, slots=True)
class BatchImported:
    account_id: uuid.UUID
    result: ImportResult | None = None
    error: str | None = None


def _spend(total: int, rows: int) -> int:
    """Soma as linhas lidas no lote; passou do teto, o lote inteiro é recusado."""
    total += rows
    if total > MAX_BATCH_ROWS:
        raise InvalidFinanceInputError(
            "Lote grande demais: envie os arquivos em partes (até 20 mil lançamentos)."
        )
    return total


def _detect(fin: Finance, content: bytes) -> uuid.UUID | None:
    """A conta da pessoa que tem o número que veio no OFX."""
    if b"<OFX>" not in content[:_SNIFF].upper():
        return None
    try:
        mac = _file_mac(fin, parse_ofx(content))
    except OfxFileError:
        return None
    owner = fin.repo.account_by_mac(fin.user_id, mac) if mac else None
    return owner.id if owner else None


def _check_accounts(fin: Finance, default: uuid.UUID, files: Sequence[BatchFile]) -> None:
    """Toda conta citada é da pessoa (senão 404 antes de ler qualquer arquivo)."""
    for account_id in {default, *(f.account_id for f in files if f.account_id)}:
        _account_or_raise(fin, account_id)


def preview_batch(
    fin: Finance, default: uuid.UUID, files: Sequence[BatchFile]
) -> list[BatchPreview]:
    """Prévia de vários arquivos. A conta de cada um: a escolhida, a do número do OFX ou a
    padrão. O que um arquivo anterior do lote já traz conta como repetido, e dois números
    de conta diferentes na mesma conta aparecem como conta errada (a importação, em
    ordem, recusaria o segundo)."""
    _check_accounts(fin, default, files)
    seen: dict[uuid.UUID, set[str]] = {}
    numbers: dict[uuid.UUID, str] = {}
    contents: set[tuple[uuid.UUID, bytes]] = set()
    claimed: set[uuid.UUID] = set()  # lançamentos de recorrente que um arquivo anterior cobre
    found: list[BatchPreview] = []
    total = 0
    for file in files:
        detected = None if file.account_id else _detect(fin, file.content)
        account_id = file.account_id or detected or default
        try:
            result = preview(
                fin, account_id, file.content, claimed=claimed, earlier=seen.get(account_id)
            )
        except MappingNeededError:
            found.append(BatchPreview(account_id, detected is not None, needs_mapping=True))
            continue
        except DomainError as exc:
            found.append(BatchPreview(account_id, detected is not None, error=str(exc)))
            continue
        total = _spend(total, len(result.rows) + len(result.errors))
        known = seen.setdefault(account_id, set())
        rows = result.rows
        mismatch = result.account_mismatch or (
            result.number_mac is not None
            and numbers.get(account_id, result.number_mac) != result.number_mac
        )
        digest = (account_id, hashlib.sha256(file.content).digest())
        repeated = result.already_imported or digest in contents
        # Só o que a importação aceitaria conta para os arquivos seguintes (a recusada e a que
        # já foi importada ou está repetida não tomam nada).
        if rows and not (mismatch or result.currency_mismatch or result.kind_mismatch or repeated):
            known.update(result.keys)
            claimed.update(row.recurring.transaction_id for row in rows if row.recurring)
            contents.add(digest)
            if result.number_mac is not None:
                numbers[account_id] = result.number_mac
        result = replace(result, rows=rows, account_mismatch=mismatch, already_imported=repeated)
        found.append(BatchPreview(account_id, detected is not None, preview=result))
    return _mark_transfers(fin, found)


def _mark_transfers(fin: Finance, found: list[BatchPreview]) -> list[BatchPreview]:
    """Marca as linhas novas do lote que formam par (mesmo valor, sentidos opostos, outra
    conta da mesma moeda, até 3 dias) entre si ou com um lançamento já importado. Só
    avisa: quem liga a transferência é a pessoa, depois, no Resumo."""
    money = currencies(fin)
    fresh: dict[uuid.UUID, tuple[int, int]] = {}
    movements: list[Movement] = []
    for index, item in enumerate(found):
        preview_ = item.preview
        if preview_ is None or preview_.already_imported:
            continue
        if preview_.account_mismatch or preview_.currency_mismatch or preview_.kind_mismatch:
            continue
        for line, row in enumerate(preview_.rows):
            if not row.duplicate:
                key = uuid.uuid4()
                fresh[key] = (index, line)
                movements.append(
                    Movement(
                        key,
                        item.account_id,
                        row.posted_on,
                        row.amount,
                        money[item.account_id].value,
                    )
                )
    if not movements:
        return found
    window = timedelta(days=MAX_DAYS)
    days = [m.day for m in movements]
    for old in fin.repo.transactions(fin.user_id, start=min(days) - window, end=max(days) + window):
        if old.transfer_id is None and old.category_source != "manual":
            movements.append(
                Movement(
                    old.id, old.account_id, old.posted_on, old.amount, money[old.account_id].value
                )
            )
    marked = {
        fresh[side] for pair in suggest_transfers(movements) for side in pair if side in fresh
    }
    result = []
    for index, item in enumerate(found):
        if item.preview is None:
            result.append(item)
            continue
        rows = [
            replace(row, transfer=(index, line) in marked)
            for line, row in enumerate(item.preview.rows)
        ]
        result.append(replace(item, preview=replace(item.preview, rows=rows)))
    return result


def import_batch(
    fin: Finance, default: uuid.UUID, files: Sequence[BatchFile], *, skip_recurring: bool = True
) -> list[BatchImported]:
    """Importa um arquivo de cada vez, na ordem; o que for recusado não impede os outros
    (`import_statement` confere tudo antes de gravar)."""
    fin.repo.lock_user(fin.user_id)
    _check_accounts(fin, default, files)
    done: list[BatchImported] = []
    claimed: set[uuid.UUID] = set()
    left_out: dict[uuid.UUID, set[str]] = {}  # por conta: linhas que um arquivo deixou de fora
    total = 0
    for file in files:
        account_id = file.account_id or _detect(fin, file.content) or default
        try:
            # Ponto de retorno: um arquivo recusado não deixa nada gravado pela metade.
            with fin.repo.savepoint():
                result = import_statement(
                    fin,
                    account_id,
                    file.name,
                    file.content,
                    skip_recurring=skip_recurring,
                    claimed=claimed,
                    left_out=left_out.setdefault(account_id, set()),
                )
        except DomainError as exc:
            done.append(BatchImported(account_id, error=str(exc)))
        else:
            total = _spend(total, result.read + len(result.errors))
            done.append(BatchImported(account_id, result=result))
    return done
