"""Conferir o saldo com o banco e fechar o mês (ADR 0041), sempre da pessoa da sessão.

- **Conferir:** a pessoa diz quanto o banco mostra no último dia do mês (ou hoje, no mês em
  curso). Se bate é derivado: saldo inicial + lançamentos até aquele dia.
- **Causas:** com diferença, o app procura onde ela pode estar, só depois da última conferência
  que ainda bate (`domain/finance/balance_check.py`). Nada é corrigido sozinho.
- **Ajuste:** um lançamento visível, numa categoria fora dos totais. Último recurso.
- **Fechar:** só mês terminado, com o saldo de toda conta batendo. Pendência de categoria não
  impede. Fechado, lançamento à mão não entra, não muda de valor e não sai (`refuse_if_closed`);
  o extrato importado ainda entra e, se mudar o saldo, a tela avisa.

Cartão fica de fora: quem confere a fatura é a aba Cartões.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import (
    FinanceAccountRow,
    FinanceBalanceCheckRow,
    FinanceCategoryRow,
    FinanceClosedMonthRow,
)
from carteira.application.finance.accounts import InvalidFinanceInputError, ensure_categories
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.reconciliation import count_pending
from carteira.application.finance.transactions import (
    TransactionInput,
    TransactionView,
    create_transaction,
    refuse_if_closed,
    view,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.balance_check import CauseKind, Entry, causes
from carteira.domain.finance.categories import ADJUSTMENT_CATEGORY, CategoryKind
from carteira.domain.money import Currency

_ZERO = Decimal(0)
_DAY = timedelta(days=1)
_LIMIT = Decimal("1e13")

type DayMoves = Mapping[date, tuple[Decimal, Decimal]]


@dataclass(frozen=True, slots=True)
class BalanceDay:
    day: date
    came_in: Decimal
    went_out: Decimal
    balance: Decimal  # no fim do dia


@dataclass(frozen=True, slots=True)
class CauseView:
    kind: CauseKind
    explains: bool
    entries: tuple[TransactionView, ...]
    start: date | None
    end: date | None


@dataclass(frozen=True, slots=True)
class AccountClosing:
    account_id: uuid.UUID
    name: str
    currency: Currency
    opening_balance: Decimal
    opening_date: date
    starting: Decimal  # antes do primeiro dia mostrado
    balance: Decimal  # no app, em `as_of`
    days: list[BalanceDay]
    checked_on: date | None
    bank_balance: Decimal | None  # o que a pessoa informou
    difference: Decimal | None  # app menos banco, no dia da conferência
    statement_balance: Decimal | None  # o que o extrato diz, se serve para `as_of`
    causes: list[CauseView]


@dataclass(frozen=True, slots=True)
class Closing:
    month: YearMonth
    as_of: date
    over: bool  # o mês já acabou: dá para fechar
    closed: bool
    ready: bool  # todo saldo conferido e batendo no último dia
    pending: int
    accounts: list[AccountClosing]
    last_closed: YearMonth | None


class _Balances:
    """Os saldos de cada conta (sem cartão) em qualquer dia até `end`, lidos uma vez."""

    def __init__(self, fin: Finance, end: date) -> None:
        self.moves: dict[uuid.UUID, dict[date, tuple[Decimal, Decimal]]] = defaultdict(dict)
        for account, day, into, out in fin.repo.balance_days(fin.user_id, end):
            self.moves[account][day] = (into, out)

    def at(self, account: FinanceAccountRow, day: date) -> Decimal:
        moved = (i - o for on, (i, o) in self.moves[account.id].items() if on <= day)
        return account.opening_balance + sum(moved, _ZERO)


def _accounts(fin: Finance, as_of: date) -> list[FinanceAccountRow]:
    return [
        row
        for row in fin.repo.accounts(fin.user_id)
        if row.kind != AccountKind.CREDIT_CARD.value
        and not row.is_archived
        and row.opening_date <= as_of
    ]


def _as_of(month: YearMonth, today: date) -> date:
    if month.first_day() > today:
        raise InvalidFinanceInputError("Esse mês ainda não começou.")
    return min(month.last_day(), today)


def _days(
    account: FinanceAccountRow, moves: DayMoves, month: YearMonth, as_of: date, starting: Decimal
) -> list[BalanceDay]:
    """Um ponto por dia, com ou sem movimento: a linha do gráfico não pula dias."""
    balance, day = starting, max(month.first_day(), account.opening_date)
    found = []
    while day <= as_of:
        into, out = moves.get(day, (_ZERO, _ZERO))
        balance += into - out
        found.append(BalanceDay(day, into, out, balance))
        day += _DAY
    return found


def closing(fin: Finance, month: YearMonth, today: date) -> Closing:
    as_of = _as_of(month, today)
    balances = _Balances(fin, as_of)
    checks: dict[uuid.UUID, list[FinanceBalanceCheckRow]] = defaultdict(list)
    for check in fin.repo.balance_checks(fin.user_id):
        checks[check.account_id].append(check)
    closed = [YearMonth.from_date(row.month) for row in fin.repo.closed_months(fin.user_id)]
    accounts = [
        _account(fin, row, (month, as_of), balances, checks[row.id])
        for row in _accounts(fin, as_of)
    ]
    return Closing(
        month=month,
        as_of=as_of,
        over=today >= month.last_day(),
        closed=month in closed,
        ready=bool(accounts)
        and all(a.difference == 0 and a.checked_on == month.last_day() for a in accounts),
        pending=count_pending(fin, month),
        accounts=accounts,
        last_closed=max(closed, default=None),
    )


def _account(
    fin: Finance,
    account: FinanceAccountRow,
    period: tuple[YearMonth, date],
    balances: _Balances,
    checks: Sequence[FinanceBalanceCheckRow],
) -> AccountClosing:
    month, as_of = period
    moves = balances.moves[account.id]
    first = max(month.first_day(), account.opening_date)
    starting = balances.at(account, first - _DAY)
    balance = balances.at(account, as_of)
    check = next((c for c in checks if c.month == month.first_day()), None)
    difference = None
    found: list[CauseView] = []
    if check is not None:
        difference = balances.at(account, check.checked_on) - check.balance
        if difference != 0:
            # Só depois da última conferência que ainda bate: antes dela está certo.
            good = [
                c.checked_on
                for c in checks
                if account.opening_date <= c.checked_on < check.checked_on
                and balances.at(account, c.checked_on) == c.balance
            ]
            start = max(good) + _DAY if good else account.opening_date
            found = _causes(fin, account, difference, start, check.checked_on, checked=bool(good))
    # O saldo do extrato vale para `as_of` só se nada mexeu na conta entre os dois dias.
    informed = account.bank_balance_date
    fits = (
        account.bank_balance is not None
        and informed is not None
        and first <= informed <= as_of
        and not any(day > informed for day in moves)
    )
    return AccountClosing(
        account_id=account.id,
        name=account.name,
        currency=Currency(account.currency),
        opening_balance=account.opening_balance,
        opening_date=account.opening_date,
        starting=starting,
        balance=balance,
        days=_days(account, moves, month, as_of, starting),
        checked_on=check.checked_on if check else None,
        bank_balance=check.balance if check else None,
        difference=difference,
        statement_balance=account.bank_balance if fits else None,
        causes=found,
    )


def _causes(
    fin: Finance,
    account: FinanceAccountRow,
    difference: Decimal,
    start: date,
    end: date,
    *,
    checked: bool,
) -> list[CauseView]:
    same_currency = {
        row.id
        for row in fin.repo.accounts(fin.user_id)
        if row.currency == account.currency and row.id != account.id
    }
    here: list[Entry] = []
    elsewhere: list[Entry] = []
    imported = False
    for key, owner, day, amount, origin, transfer in fin.repo.amounts_between(
        fin.user_id, start, end
    ):
        entry = Entry(key, day, amount, origin == "manual")
        if owner == account.id:
            here.append(entry)
            imported = imported or origin != "manual"
        elif owner in same_currency and not transfer:
            elsewhere.append(entry)
    found = causes(
        difference,
        here,
        elsewhere,
        start=start,
        end=end,
        imported=imported or account.bank_balance_date is not None,
        opening_checked=checked,
    )
    ids = [key for cause in found for key in cause.entries]
    currency = Currency(account.currency)
    # Só o que vai para a tela é decifrado.
    shown = {
        row.id: view(fin, row, currency) for row in fin.repo.transactions_by_ids(fin.user_id, ids)
    }
    return [
        CauseView(c.kind, c.explains, tuple(shown[key] for key in c.entries), c.start, c.end)
        for c in found
    ]


def _open_account(
    fin: Finance, account_id: uuid.UUID, month: YearMonth, as_of: date
) -> FinanceAccountRow:
    row = fin.repo.account(fin.user_id, account_id)
    if row is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    if row.kind == AccountKind.CREDIT_CARD.value:
        raise FinanceConflictError("O cartão se confere pela fatura, em Cartões.")
    if row.opening_date > as_of:
        raise FinanceConflictError("O saldo inicial desta conta é de depois desse mês.")
    refuse_if_closed(fin, month.first_day())
    return row


def _check_of(
    fin: Finance, account_id: uuid.UUID, month: YearMonth
) -> FinanceBalanceCheckRow | None:
    rows = fin.repo.balance_checks(fin.user_id)
    return next(
        (r for r in rows if (r.account_id, r.month) == (account_id, month.first_day())), None
    )


def check_balance(
    fin: Finance, account_id: uuid.UUID, month: YearMonth, balance: Decimal, today: date
) -> None:
    """O saldo que o banco mostra; informar de novo troca o anterior."""
    if abs(balance) >= _LIMIT or balance != round(balance, 2):
        raise InvalidFinanceInputError("Saldo fora do intervalo (até 2 casas).")
    as_of = _as_of(month, today)
    fin.repo.lock_user(fin.user_id)
    account = _open_account(fin, account_id, month, as_of)
    row = _check_of(fin, account.id, month)
    if row is not None:
        row.checked_on, row.balance = as_of, balance
    else:
        fin.repo.add_balance_check(
            FinanceBalanceCheckRow(
                user_id=fin.user_id,
                account_id=account.id,
                month=month.first_day(),
                checked_on=as_of,
                balance=balance,
            )
        )
    fin.audit.record(fin.user_id, "finance.balance_checked", "saldo conferido")


def _adjustment_category(fin: Finance) -> FinanceCategoryRow:
    wanted = (CategoryKind.EXPENSE.value, ADJUSTMENT_CATEGORY)
    ensure_categories(fin)
    new = wanted not in {(c.kind, c.name) for c in fin.repo.categories(fin.user_id)}
    if new:
        fin.repo.add_categories(fin.user_id, [wanted])
    row = next(c for c in fin.repo.categories(fin.user_id) if (c.kind, c.name) == wanted)
    if new:
        row.is_neutral = True
    elif not row.is_neutral:
        raise FinanceConflictError(
            f"Você já tem uma categoria “{ADJUSTMENT_CATEGORY}” que conta como gasto. Mude o "
            "nome dela para o app poder criar o ajuste."
        )
    return row


def adjust(fin: Finance, account_id: uuid.UUID, month: YearMonth, today: date) -> uuid.UUID:
    """Um lançamento do tamanho da diferença, no dia da conferência: o saldo passa a bater."""
    as_of = _as_of(month, today)
    fin.repo.lock_user(fin.user_id)
    account = _open_account(fin, account_id, month, as_of)
    check = _check_of(fin, account.id, month)
    if check is None:
        raise FinanceConflictError("Informe antes quanto há no banco.")
    difference = _Balances(fin, check.checked_on).at(account, check.checked_on) - check.balance
    if difference == 0:
        raise FinanceConflictError("O saldo já bate: não há o que ajustar.")
    created = create_transaction(
        fin,
        TransactionInput(
            account_id=account.id,
            posted_on=check.checked_on,
            amount=-difference,
            description=ADJUSTMENT_CATEGORY,
            category_id=_adjustment_category(fin).id,
        ),
    )
    fin.audit.record(fin.user_id, "finance.balance_adjusted", "ajuste de saldo")
    return created


def close_month(fin: Finance, month: YearMonth, today: date) -> None:
    fin.repo.lock_user(fin.user_id)
    found = closing(fin, month, today)
    if found.closed:
        return
    if not found.over:
        raise FinanceConflictError("O mês ainda não acabou: dá para conferir, mas não fechar.")
    if not found.accounts:
        raise FinanceConflictError("Nenhuma conta tinha saldo nesse mês.")
    if not found.ready:
        raise FinanceConflictError("Confira o saldo de todas as contas antes de fechar o mês.")
    fin.repo.add_closed_month(FinanceClosedMonthRow(user_id=fin.user_id, month=month.first_day()))
    fin.audit.record(fin.user_id, "finance.month_closed", str(month))


def reopen_month(fin: Finance, month: YearMonth) -> None:
    fin.repo.lock_user(fin.user_id)
    for row in fin.repo.closed_months(fin.user_id):
        if row.month == month.first_day():
            fin.repo.delete_closed_month(row)
            fin.audit.record(fin.user_id, "finance.month_reopened", str(month))
            return
    raise FinanceNotFoundError("Esse mês não está fechado.")
