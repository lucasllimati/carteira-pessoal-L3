"""O dia em que o dinheiro da conta acaba, pelo que já está marcado (ADR 0042).

Parte do saldo de hoje das contas de uso (corrente e dinheiro) em reais. Entram os recorrentes em
aberto, as faturas que vencem e os lançamentos já feitos com data futura. Ficam de fora o gasto
do dia a dia e o que os outros devem: só servem de sugestão do que resolveria.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceAccountRow
from carteira.application.finance.cards import invoice
from carteira.application.finance.context import DESCRIPTION, Finance
from carteira.application.finance.receivables import total_owed
from carteira.application.finance.recurring import OccurrenceState, month_occurrences
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cash import CashAhead, Due, cash_ahead
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

HORIZON = 45
MAX_HORIZON = 180
_ZERO = Decimal(0)
_IN_USE = {AccountKind.CHECKING.value, AccountKind.CASH.value}


@dataclass(frozen=True, slots=True)
class CashView:
    ahead: CashAhead
    saved: Decimal  # poupança: dá para tirar de lá
    owed: Decimal  # o que os outros devem: dá para cobrar


def _months(first: date, last: date) -> list[YearMonth]:
    found = [YearMonth.from_date(first)]
    while found[-1] < YearMonth.from_date(last):
        found.append(found[-1].next())
    return found


def _balances(fin: Finance, accounts: list[FinanceAccountRow], today: date) -> dict[str, Decimal]:
    """Somado por tipo de conta, até hoje."""
    moved: dict[object, Decimal] = {}
    for key, _, into, out in fin.repo.balance_days(fin.user_id, today):
        moved[key] = moved.get(key, _ZERO) + into - out
    found: dict[str, Decimal] = {}
    for row in accounts:
        if row.opening_date <= today:
            total = row.opening_balance + moved.get(row.id, _ZERO)
            found[row.kind] = found.get(row.kind, _ZERO) + total
    return found


def cash(fin: Finance, today: date, days: int = HORIZON) -> CashView | None:
    """`None` sem conta corrente nem dinheiro: não há saldo de que sentir falta."""
    tomorrow, last = today + timedelta(days=1), today + timedelta(days=days)
    accounts = [
        row
        for row in fin.repo.accounts(fin.user_id)
        if not row.is_archived and row.currency == Currency.BRL.value
    ]
    in_use = {row.id for row in accounts if row.kind in _IN_USE}
    if not in_use:
        return None
    cards = [row for row in accounts if row.kind == AccountKind.CREDIT_CARD.value]
    dues: list[Due] = []
    for month in _months(today, last):
        for item in month_occurrences(fin, month):
            if item.state is not OccurrenceState.OPEN or item.account_id not in in_use:
                continue
            if cards and "FATURA" in normalize(item.description):
                continue  # a fatura do cartão já entra com o valor certo
            # O que vencia hoje e ainda não apareceu sai amanhã.
            on = tomorrow if item.on == today else item.on
            dues.append(Due(on, item.amount, item.description, "recurring"))
        for card in cards:
            bill = invoice(fin, card.id, month.year, month.month, today)
            left = bill.total - bill.paid + sum((abs(p.amount) for p in bill.projected), _ZERO)
            if left > 0 and bill.due >= today:
                due = max(bill.due, tomorrow)
                dues.append(Due(due, -left, f"Fatura {card.name}", "invoice"))
    dues += [
        Due(row.posted_on, row.amount, fin.open(DESCRIPTION, row.description), "entry")
        for row in fin.repo.transactions(fin.user_id, account_ids=in_use, start=tomorrow, end=last)
    ]
    totals = _balances(fin, accounts, today)
    start = sum((totals.get(kind, _ZERO) for kind in _IN_USE), _ZERO)
    return CashView(
        ahead=cash_ahead(start, dues, today, last),
        saved=max(totals.get(AccountKind.SAVINGS.value, _ZERO), _ZERO),
        owed=total_owed(fin),
    )
