"""Aporte mensal planejado e feito da carteira em uso (ver `domain/portfolio/contribution_plan`)."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    ContributionPlanRepository,
    HoldingRepository,
    LedgerRepository,
)
from carteira.application.holdings import entries_until, list_holdings
from carteira.domain.calendar import YearMonth
from carteira.domain.holdings import cash_moves
from carteira.domain.money import Currency
from carteira.domain.portfolio.contribution_plan import (
    MonthContribution,
    PlanStep,
    monthly_contributions,
)
from carteira.domain.portfolio.history import money_in

MONTHS = 12


@dataclass(frozen=True, slots=True)
class CurrencyContributions:
    currency: Currency
    months: list[MonthContribution]


def load_contributions(
    ledger: LedgerRepository,
    holdings: HoldingRepository,
    plans: ContributionPlanRepository,
    user_id: uuid.UUID,
    today: date,
    *,
    until: YearMonth | None = None,
) -> list[CurrencyContributions]:
    """12 meses até `until` (por padrão, e no máximo, o atual), ele por último.

    Reais sempre; dólar só com plano ou movimento nesses meses.

    A reserva de emergência fica fora, como no resto da carteira.
    """
    stocks: dict[Currency, list[tuple[date, Decimal]]] = {}
    for flow in money_in(ledger.list_ledger(user_id)):
        if flow.day <= today:
            stocks.setdefault(flow.amount.currency, []).append((flow.day, flow.amount.amount))
    others: dict[Currency, list[tuple[date, Decimal]]] = {}
    for view in list_holdings(holdings, user_id):
        if not view.is_emergency_reserve:
            others.setdefault(view.currency, []).extend(
                cash_moves(entries_until(view, today), view.currency)
            )
    steps: dict[Currency, list[PlanStep]] = {}
    for row in plans.list_rows(user_id):
        steps.setdefault(Currency(row.currency), []).append(
            PlanStep(YearMonth.from_date(row.start_month), row.monthly_amount)
        )
    current = YearMonth.from_date(today)
    last = min(until, current) if until is not None else current
    result = [
        CurrencyContributions(
            currency,
            monthly_contributions(
                stocks.get(currency, []),
                others.get(currency, []),
                steps.get(currency, []),
                last,
                MONTHS,
            ),
        )
        for currency in (Currency.BRL, Currency.USD)
    ]
    return [
        item
        for item in result
        if item.currency is Currency.BRL
        or any(m.stocks or m.holdings or m.planned for m in item.months)
    ]


def set_plan(  # noqa: PLR0917 - repositórios + dados da mudança
    plans: ContributionPlanRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    currency: Currency,
    amount: Decimal | None,
    today: date,
) -> None:
    """Combina o aporte a partir deste mês; `None` tira o plano deste mês em diante."""
    start = YearMonth.from_date(today).first_day()
    plans.set(user_id, currency.value, start, amount if amount is not None else Decimal(0))
    audit.record(user_id, "contribution_plan.updated", "Aporte mensal planejado")
