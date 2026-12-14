"""Reserva de emergência: os investimentos marcados, fora do patrimônio.

Por moeda: valor atual, quanto rendeu (último mês com saldo informado, 12 meses e
total), a série mensal dos últimos 12 meses e a meta (custo mensal x meses), com os
meses de custo que a reserva cobre hoje.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    HoldingRepository,
    LedgerRepository,
    ReserveRepository,
)
from carteira.application.holdings import HoldingView, list_holdings
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.holdings import MonthYield, ReserveGoal, combine_monthly, months_covered
from carteira.domain.money import Currency, Money

_SERIES_MONTHS = 12
CURRENCY_LABEL = {Currency.BRL: "reais", Currency.USD: "dólares"}


class ReserveGoalNotFoundError(DomainError):
    """Sem meta da reserva nesta moeda."""


@dataclass(frozen=True, slots=True)
class ReserveView:
    currency: Currency
    current_value: Money
    deposits: Money
    yield_total: Money
    yield_12_months: Money
    last_known: MonthYield | None  # último mês com saldo informado
    monthly: tuple[MonthYield, ...]  # últimos 12 meses, do mais antigo ao atual
    goal: ReserveGoal | None
    months_covered: Decimal | None
    holdings: int
    locked_value: Money  # parte que só vence depois de hoje (não dá para sacar já)


def reserve_overview(
    holding_repo: HoldingRepository,
    reserve_repo: ReserveRepository,
    user_id: uuid.UUID,
    today: date,
) -> list[ReserveView]:
    by_currency: defaultdict[Currency, list[HoldingView]] = defaultdict(list)
    for view in list_holdings(holding_repo, user_id):
        if view.is_emergency_reserve:
            by_currency[view.currency].append(view)
    goals = {
        Currency(row.currency): ReserveGoal(
            Money(row.monthly_cost, Currency(row.currency)), row.months
        )
        for row in reserve_repo.goals(user_id)
    }
    return [
        _overview(currency, by_currency.get(currency, []), goals.get(currency), today)
        for currency in sorted(by_currency.keys() | goals.keys())
    ]


def _overview(
    currency: Currency, views: list[HoldingView], goal: ReserveGoal | None, today: date
) -> ReserveView:
    month = YearMonth.from_date(today)
    zero = Money.zero(currency)
    value, deposits, gained, locked = zero, zero, zero, zero
    for view in views:
        value += view.summary.current_value
        if view.maturity_date is not None and view.maturity_date > today:
            locked += view.summary.current_value
        deposits += view.summary.deposits
        gained += view.summary.yield_amount
    series = combine_monthly(view.monthly(month) for view in views)
    recent = [item for item in series if item.month > month.shift(-_SERIES_MONTHS)]
    known = [item for item in series if item.known]
    last_year = zero
    for item in recent:
        last_year += item.amount
    return ReserveView(
        currency=currency,
        current_value=value,
        deposits=deposits,
        yield_total=gained,
        yield_12_months=last_year,
        last_known=known[-1] if known else None,
        monthly=tuple(recent),
        goal=goal,
        # Só o que dá para sacar já cobre um imprevisto (revisão 2026-12-14).
        months_covered=months_covered(value - locked, goal) if goal is not None else None,
        holdings=len(views),
        locked_value=locked,
    )


def set_goal(
    ledger_repo: LedgerRepository,
    reserve_repo: ReserveRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    goal: ReserveGoal,
) -> None:
    currency = goal.monthly_cost.currency
    if goal.monthly_cost.amount != goal.monthly_cost.amount.quantize(Decimal("0.01")):
        raise DomainError("Custo mensal com até 2 casas decimais.")
    if goal.monthly_cost.amount >= Decimal(10) ** 15:
        raise DomainError("Custo mensal fora do intervalo aceito.")
    ledger_repo.lock_user(user_id)
    reserve_repo.set_goal(user_id, currency.value, goal.monthly_cost.amount, goal.months)
    audit.record(user_id, "reserve.goal_set", f"Meta da reserva em {CURRENCY_LABEL[currency]}")


def delete_goal(
    ledger_repo: LedgerRepository,
    reserve_repo: ReserveRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    currency: Currency,
) -> None:
    ledger_repo.lock_user(user_id)
    if not reserve_repo.delete_goal(user_id, currency.value):
        raise ReserveGoalNotFoundError("Sem meta da reserva nesta moeda.")
    audit.record(user_id, "reserve.goal_deleted", f"Meta da reserva em {CURRENCY_LABEL[currency]}")
