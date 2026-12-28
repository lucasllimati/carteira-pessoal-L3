"""Open Finance (ADR 0046): liga contas do banco às de Finanças e traz os lançamentos.

- Desligado até a pessoa pôr as próprias chaves da Pluggy e aceitar o envio. As chaves ficam
  cifradas com a chave dela e nunca voltam numa resposta.
- Cada conta ligada tem um começo (`since`): nada de antes é pedido à Pluggy nem gravado.
- A leitura passa pela mesma importação do arquivo: regras, categoria de sempre, recorrentes e
  o que já está no app (digitado, OFX ou planilha) não entra de novo.
- Conta nova nasce com o saldo que o banco mostra hoje menos o que se mexeu desde o começo:
  o saldo bate com o do banco sem trazer o histórico.
- A Pluggy é consultada antes da trava da pessoa: rede lenta não segura as outras gravações.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from carteira.adapters.connectors.ofx.parser import OfxStatement
from carteira.adapters.connectors.pluggy.client import (
    BankKeys,
    BankProblem,
    BankSession,
    BankSource,
    BankSourceError,
)
from carteira.adapters.connectors.pluggy.reader import (
    BankAccount,
    BankBoxes,
    BankInvestment,
    consent_ends,
    needs_renewal,
    read_accounts,
    read_boxes,
    read_investments,
    read_statement,
)
from carteira.adapters.persistence.models import (
    FinanceBankAccessRow,
    FinanceBankBoxRow,
    FinanceBankLinkRow,
)
from carteira.application.finance.accounts import (
    AccountInput,
    AccountView,
    InvalidFinanceInputError,
    clean_name,
    create_account,
    list_accounts,
)
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.imports import import_from_bank
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.money import Currency

CLIENT_ID = "finance_bank_access.client_id"
CLIENT_SECRET = "finance_bank_access.client_secret"  # noqa: S105 - nome da coluna
ITEM = "finance_bank_links.item_id"
EXTERNAL = "finance_bank_links.external_id"

MAX_BACK = timedelta(days=365)  # a Pluggy guarda até 12 meses
RECENT = timedelta(days=60)  # depois da primeira vez, basta reler o que ainda pode mudar
EVERY = timedelta(hours=12)  # a Pluggy atualiza uma vez por dia
MAX_LINKS = 20
MAX_PREVIEW = 100
CONSENT_NOTICE = timedelta(days=7)  # quanto antes avisar que a autorização acaba
_DUE_DAY = 10
_CLOSES_BEFORE = 7
_MONTH_DAYS = 30

_MESSAGES = {
    BankProblem.KEYS: "A Pluggy recusou as chaves. Confira ou gere outras e ligue de novo.",
    BankProblem.NOT_FOUND: (
        "A Pluggy não achou essa conexão. Confira se copiou o Item ID do banco, e não o Client ID."
    ),
    BankProblem.UNAVAILABLE: "A Pluggy não respondeu. Tente de novo em alguns minutos.",
}


@dataclass(frozen=True, slots=True)
class Offer:
    """Uma conta que a conexão oferece e, se já ligada, com qual conta do app."""

    account: BankAccount
    linked_to: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class Choice:
    external_id: uuid.UUID
    account_id: uuid.UUID | None  # None = criar uma conta nova
    name: str | None = None  # o da conta nova; sem ele, banco e tipo


@dataclass(frozen=True, slots=True)
class LinkView:
    id: uuid.UUID
    account_id: uuid.UUID
    bank: str
    since: date
    status: str
    synced_at: datetime
    due: bool


@dataclass(frozen=True, slots=True)
class Synced:
    account_id: uuid.UUID
    bank: str
    status: str
    inserted: int = 0
    already: int = 0  # já estavam no app
    unread: int = 0
    import_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class PreviewLine:
    posted_on: date
    description: str
    amount: Decimal


@dataclass(frozen=True, slots=True)
class LinkPreview:
    """O que a ligação faria numa conta, sem gravar nada."""

    external_id: uuid.UUID
    name: str
    new_account: bool
    inserted: int
    already: int
    unread: int
    currency: Currency
    balance: Decimal  # do app, depois de ligar
    bank_balance: Decimal | None  # do banco; no cartão, nulo
    lines: list[PreviewLine]  # os que entrariam, do mais novo ao mais antigo


def _keys(fin: Finance) -> BankKeys:
    row = fin.repo.bank_access(fin.user_id)
    if row is None:
        raise FinanceConflictError("Ligue o Open Finance antes, com as chaves da Pluggy.")
    return BankKeys(fin.open(CLIENT_ID, row.client_id), fin.open(CLIENT_SECRET, row.client_secret))


def _said(error: BankSourceError) -> DomainError:
    return FinanceConflictError(_MESSAGES[error.problem])


def save_access(fin: Finance, source: BankSource, keys: BankKeys) -> None:
    """Confere as chaves na Pluggy e só então guarda."""
    try:
        source.open(keys)
    except BankSourceError as error:
        raise _said(error) from None
    fin.repo.lock_user(fin.user_id)
    sealed = (fin.seal(CLIENT_ID, keys.client_id), fin.seal(CLIENT_SECRET, keys.client_secret))
    row = fin.repo.bank_access(fin.user_id)
    if row is None:
        fin.repo.add_bank_row(
            FinanceBankAccessRow(user_id=fin.user_id, client_id=sealed[0], client_secret=sealed[1])
        )
    else:
        row.client_id, row.client_secret = sealed
    fin.audit.record(fin.user_id, "finance.bank_connected", "Open Finance ligado")


def forget_access(fin: Finance) -> None:
    """Apaga as chaves e desliga as contas. Os lançamentos que vieram ficam."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.bank_access(fin.user_id)
    if row is None:
        raise FinanceNotFoundError("O Open Finance não está ligado.")
    for link in fin.repo.bank_links(fin.user_id):
        fin.repo.delete_bank_row(link)
    fin.repo.set_bank_boxes(fin.user_id, [])
    fin.repo.delete_bank_row(row)
    fin.audit.record(fin.user_id, "finance.bank_disconnected", "Open Finance desligado")


def is_connected(fin: Finance) -> bool:
    return fin.repo.bank_access(fin.user_id) is not None


def list_links(fin: Finance, now: datetime) -> list[LinkView]:
    return [
        LinkView(
            row.id, row.account_id, row.bank, row.since, row.status, row.synced_at, _due(row, now)
        )
        for row in fin.repo.bank_links(fin.user_id)
    ]


def _due(row: FinanceBankLinkRow, now: datetime) -> bool:
    return now - row.tried_at >= EVERY


def _mac(fin: Finance, external_id: uuid.UUID) -> str:
    return fin.mac("finance-bank-account", str(external_id))


def _offered(session: BankSession, item_id: uuid.UUID) -> list[BankAccount]:
    item = session.item(item_id)
    if needs_renewal(item):
        raise FinanceConflictError("A autorização venceu: renove a conexão na Pluggy.")
    return read_accounts(item, session.accounts(item_id))


def offers(fin: Finance, source: BankSource, item_id: uuid.UUID) -> list[Offer]:
    """As contas da conexão, para a pessoa escolher onde cada uma entra."""
    try:
        found = _offered(source.open(_keys(fin)), item_id)
    except BankSourceError as error:
        raise _said(error) from None
    if not found:
        raise FinanceConflictError("Essa conexão ainda não tem conta nem cartão para mostrar.")
    linked = {row.external_mac: row.account_id for row in fin.repo.bank_links(fin.user_id)}
    return [Offer(item, linked.get(_mac(fin, item.external_id))) for item in found]


def link_accounts(
    fin: Finance,
    source: BankSource,
    item_id: uuid.UUID,
    choices: Sequence[Choice],
    *,
    since: date,
    now: datetime,
    today: date,
) -> list[Synced]:
    """Liga as contas escolhidas e já traz os lançamentos de `since` até hoje: todas ou nenhuma."""
    if not today - MAX_BACK <= since <= today:
        raise InvalidFinanceInputError("Escolha uma data dos últimos 12 meses, até hoje.")
    if len({c.external_id for c in choices}) != len(choices):
        raise InvalidFinanceInputError("A mesma conta do banco foi escolhida duas vezes.")
    chosen = [c.account_id for c in choices if c.account_id is not None]
    if len(set(chosen)) != len(chosen):
        raise InvalidFinanceInputError("Duas contas do banco não podem entrar na mesma conta.")
    try:
        session = source.open(_keys(fin))
        found = {item.external_id: item for item in _offered(session, item_id)}
        if any(c.external_id not in found for c in choices):
            raise FinanceNotFoundError("Conta do banco não encontrada nessa conexão.")
        read = [
            read_statement(
                found[c.external_id],
                session.transactions(c.external_id, since),
                since=since,
                today=today,
            )
            for c in choices
        ]
    except BankSourceError as error:
        raise _said(error) from None
    fin.repo.lock_user(fin.user_id)
    links = fin.repo.bank_links(fin.user_id)
    if len(links) + len(choices) > MAX_LINKS:
        raise FinanceConflictError(f"Até {MAX_LINKS} contas ligadas.")
    done = []
    for choice, (statement, unread) in zip(choices, read, strict=True):
        account = found[choice.external_id]
        account_id = _target(fin, choice, account, statement, since, links)
        row = FinanceBankLinkRow(
            user_id=fin.user_id,
            account_id=account_id,
            item_id=fin.seal(ITEM, str(item_id)),
            external_id=fin.seal(EXTERNAL, str(choice.external_id)),
            external_mac=_mac(fin, choice.external_id),
            bank=account.bank,
            since=since,
            status="ok",
            synced_at=now,
            tried_at=now,
        )
        fin.repo.add_bank_row(row)
        done.append(_bring(fin, row, statement, unread, now))
    fin.audit.record(
        fin.user_id,
        "finance.bank_linked",
        f"{plural.count(len(done), 'conta ligada', 'contas ligadas')} ao Open Finance",
    )
    return done


def preview_links(
    fin: Finance,
    source: BankSource,
    item_id: uuid.UUID,
    choices: Sequence[Choice],
    *,
    since: date,
    now: datetime,
    today: date,
) -> list[LinkPreview]:
    """O que ligar traria. Liga de verdade e desfaz: a conta é a mesma, sem regra repetida."""
    undo = fin.repo.savepoint()
    try:
        done = link_accounts(fin, source, item_id, choices, since=since, now=now, today=today)
        views = {view.id: view for view in list_accounts(fin)}
        return [
            _preview(fin, choice, item, views[item.account_id])
            for choice, item in zip(choices, done, strict=True)
        ]
    finally:
        undo.rollback()


def _preview(fin: Finance, choice: Choice, item: Synced, view: AccountView) -> LinkPreview:
    rows = (
        fin.repo.transactions_where(fin.user_id, import_id=item.import_id)
        if item.import_id is not None
        else []
    )
    newest = sorted(rows, key=lambda row: row.posted_on, reverse=True)[:MAX_PREVIEW]
    return LinkPreview(
        external_id=choice.external_id,
        name=view.name,
        new_account=choice.account_id is None,
        inserted=item.inserted,
        already=item.already,
        unread=item.unread,
        currency=view.currency,
        balance=view.balance.amount,
        bank_balance=None if view.bank_balance is None else view.bank_balance.amount,
        lines=[
            PreviewLine(row.posted_on, fin.open(DESCRIPTION, row.description), row.amount)
            for row in newest
        ],
    )


def _target(  # noqa: PLR0917
    fin: Finance,
    choice: Choice,
    account: BankAccount,
    statement: OfxStatement,
    since: date,
    links: Collection[FinanceBankLinkRow],
) -> uuid.UUID:
    """A conta do app que recebe: a escolhida (mesmo tipo e moeda, sem outra ligação) ou nova."""
    if _mac(fin, choice.external_id) in {row.external_mac for row in links}:
        raise FinanceConflictError("Essa conta do banco já está ligada.")
    if choice.account_id is None:
        return _new_account(fin, account, statement, since, choice.name)
    row = fin.repo.account(fin.user_id, choice.account_id)
    if row is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    if row.id in {link.account_id for link in links}:
        raise FinanceConflictError("Essa conta já recebe de outra conta do banco.")
    card = AccountKind.CREDIT_CARD.value
    if (row.kind == card) != (account.kind.value == card) or row.kind == AccountKind.CASH.value:
        raise FinanceConflictError("Cartão entra em cartão, e conta entra em conta.")
    if row.currency != account.currency:
        raise FinanceConflictError("A moeda da conta do banco é diferente.")
    return row.id


def _new_account(
    fin: Finance,
    account: BankAccount,
    statement: OfxStatement,
    since: date,
    name: str | None,
) -> uuid.UUID:
    card = account.kind is AccountKind.CREDIT_CARD
    due = account.due_day or _DUE_DAY
    closing = account.closing_day or (due - _CLOSES_BEFORE - 1) % _MONTH_DAYS + 1
    moved = sum((item.amount for item in statement.transactions), Decimal(0))
    return create_account(
        fin,
        AccountInput(
            name=name or _free_name(fin, account),
            institution=account.institution,
            kind=account.kind,
            currency=Currency(account.currency),
            opening_balance=Decimal(0) if account.balance is None else account.balance - moved,
            opening_date=since,
            closing_day=closing if card else None,
            due_day=due if card else None,
        ),
    )


_SUFFIX = {
    AccountKind.CREDIT_CARD: "cartão",
    AccountKind.SAVINGS: "poupança",
}


def _free_name(fin: Finance, account: BankAccount) -> str:
    suffix = _SUFFIX.get(account.kind, "conta")
    try:
        base = clean_name(f"{account.bank[:45]} {suffix}", 60)
    except DomainError:  # o nome do banco traz algo que parece número de conta
        base = f"Banco {suffix}"
    taken = {row.name.casefold() for row in fin.repo.accounts(fin.user_id)}
    name, number = base, 1
    while name.casefold() in taken:
        number += 1
        name = f"{base} {number}"
    return name


def _bring(
    fin: Finance, row: FinanceBankLinkRow, statement: OfxStatement, unread: int, now: datetime
) -> Synced:
    result = import_from_bank(fin, row.account_id, f"Open Finance {row.bank}", statement)
    row.status, row.synced_at, row.tried_at = "ok", now, now
    return Synced(
        row.account_id,
        row.bank,
        "ok",
        result.inserted,
        result.duplicates + result.recurring_skipped,
        unread,
        result.import_id,
    )


@dataclass(frozen=True, slots=True)
class _Fetched:
    link: uuid.UUID
    status: str
    statement: OfxStatement | None = None
    unread: int = 0


def sync(
    fin: Finance, source: BankSource, *, now: datetime, today: date, only_due: bool
) -> list[Synced]:
    """Traz o que é novo em cada conta ligada. Uma que falhe não impede as outras."""
    links = [r for r in fin.repo.bank_links(fin.user_id) if not only_due or _due(r, now)]
    if not links:
        return []
    fetched = _fetch_all(fin, source, links, today)
    boxes = _fetch_boxes(fin, source)
    fin.repo.lock_user(fin.user_id)
    if boxes is not None:
        _keep_boxes(fin, boxes, now)
    current = {row.id: row for row in fin.repo.bank_links(fin.user_id)}
    done = []
    for item in fetched:
        row = current.get(item.link)
        if row is None:  # desligada enquanto a Pluggy respondia
            continue
        if item.statement is None:
            done.append(_failed(row, item.status, now))
            continue
        try:
            with fin.repo.savepoint():
                done.append(_bring(fin, row, item.statement, item.unread, now))
        except DomainError:
            done.append(_failed(row, "failed", now))
    return done


def _fetch_boxes(fin: Finance, source: BankSource) -> list[BankBoxes] | None:
    """As caixinhas de todas as conexões; `None` se alguma falhou (fica o total de antes)."""
    items = {uuid.UUID(fin.open(ITEM, row.item_id)) for row in fin.repo.bank_links(fin.user_id)}
    try:
        session = source.open(_keys(fin))
        return read_boxes([row for item in sorted(items) for row in session.investments(item)])
    except BankSourceError:
        return None


def _keep_boxes(fin: Finance, boxes: list[BankBoxes], now: datetime) -> None:
    fin.repo.set_bank_boxes(
        fin.user_id,
        [
            FinanceBankBoxRow(
                user_id=fin.user_id,
                bank=box.bank,
                cdi_pct=box.cdi_pct,
                gross=box.gross,
                net=box.net,
                deposits=box.deposits,
                seen_at=now,
            )
            for box in boxes
        ],
    )


def _failed(row: FinanceBankLinkRow, status: str, now: datetime) -> Synced:
    """Falha conta como tentativa: a tela não insiste a cada abertura."""
    row.status, row.tried_at = status, now
    return Synced(row.account_id, row.bank, status)


def _fetch_all(
    fin: Finance, source: BankSource, links: Sequence[FinanceBankLinkRow], today: date
) -> list[_Fetched]:
    try:
        session = source.open(_keys(fin))
    except BankSourceError as error:
        status = "renew" if error.problem is BankProblem.KEYS else "failed"
        return [_Fetched(row.id, status) for row in links]
    items: dict[uuid.UUID, dict[uuid.UUID, BankAccount] | str] = {}
    found = []
    for row in links:
        item_id = uuid.UUID(fin.open(ITEM, row.item_id))
        if item_id not in items:
            items[item_id] = _item_accounts(session, item_id)
        accounts = items[item_id]
        if isinstance(accounts, str):
            found.append(_Fetched(row.id, accounts))
            continue
        external = uuid.UUID(fin.open(EXTERNAL, row.external_id))
        account = accounts.get(external)
        if account is None:  # reconectar na Pluggy troca os ids: precisa ligar de novo
            found.append(_Fetched(row.id, "renew"))
            continue
        # Desde a última leitura boa: meses de falha não deixam buraco.
        since = max(row.since, row.synced_at.date() - RECENT)
        try:
            rows = session.transactions(external, since)
        except BankSourceError:
            found.append(_Fetched(row.id, "failed"))
            continue
        statement, unread = read_statement(account, rows, since=since, today=today)
        found.append(_Fetched(row.id, "ok", statement, unread))
    return found


def _item_accounts(session: BankSession, item_id: uuid.UUID) -> dict[uuid.UUID, BankAccount] | str:
    try:
        item = session.item(item_id)
        if needs_renewal(item):
            return "renew"
        return {a.external_id: a for a in read_accounts(item, session.accounts(item_id))}
    except BankSourceError as error:
        return "failed" if error.problem is BankProblem.UNAVAILABLE else "renew"


def bank_investments(fin: Finance, source: BankSource) -> list[BankInvestment]:
    """Os investimentos das conexões já ligadas. Nada é gravado."""
    items = {uuid.UUID(fin.open(ITEM, row.item_id)) for row in fin.repo.bank_links(fin.user_id)}
    if not items:
        raise FinanceConflictError("Ligue uma conta do banco antes de comparar.")
    try:
        session = source.open(_keys(fin))
    except BankSourceError as error:
        raise _said(error) from None
    try:
        return [i for item in sorted(items) for i in read_investments(session.investments(item))]
    except BankSourceError as error:
        if error.problem is BankProblem.UNAVAILABLE:
            raise _said(error) from None
        # As chaves abriram: é o acesso aos investimentos que a conexão não dá.
        raise FinanceConflictError(
            "A Pluggy não liberou os investimentos dessa conexão. Os lançamentos seguem normais."
        ) from None


@dataclass(frozen=True, slots=True)
class Consent:
    """Uma ligação que precisa de atenção: a autorização acabou ou acaba em `ends`."""

    bank: str
    ends: date | None


def check_consents(fin: Finance, source: BankSource, today: date) -> list[Consent]:
    """Só pergunta à Pluggy se cada autorização vale: não traz nem grava lançamento. A que
    acabou fica marcada para a tela. Sem resposta, vale o que já se sabia."""
    links = fin.repo.bank_links(fin.user_id)
    if not links:
        return []
    ends: dict[uuid.UUID, date | None] = {}
    try:
        session = source.open(_keys(fin))
        for row in links:
            item_id = uuid.UUID(fin.open(ITEM, row.item_id))
            if item_id not in ends:
                item = session.item(item_id)
                until = consent_ends(item)
                over = needs_renewal(item) or (until is not None and until < today)
                ends[item_id] = date.min if over else until
            if ends[item_id] == date.min:
                row.status = "renew"
    except BankSourceError as error:
        if error.problem is not BankProblem.UNAVAILABLE:
            for row in links:
                row.status = "renew"
    found: dict[str, Consent] = {}
    for row in links:
        until = ends.get(uuid.UUID(fin.open(ITEM, row.item_id)))
        if row.status == "renew":
            found[row.bank] = Consent(row.bank, None)
        elif until is not None and until <= today + CONSENT_NOTICE:
            found.setdefault(row.bank, Consent(row.bank, until))
    return list(found.values())


def unlink(fin: Finance, link_id: uuid.UUID) -> None:
    """Para de trazer. A conta e os lançamentos ficam."""
    fin.repo.lock_user(fin.user_id)
    row = next((r for r in fin.repo.bank_links(fin.user_id) if r.id == link_id), None)
    if row is None:
        raise FinanceNotFoundError("Ligação não encontrada.")
    fin.repo.delete_bank_row(row)
    if not fin.repo.bank_links(fin.user_id):
        fin.repo.set_bank_boxes(fin.user_id, [])
    fin.audit.record(fin.user_id, "finance.bank_unlinked", "conta desligada do Open Finance")
