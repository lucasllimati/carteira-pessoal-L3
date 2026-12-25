"""Planejar os gastos: cofrinho dos gastos do ano (B3) e inflação pessoal (B5), em reais.

- **Cofrinho:** sai das previsões que não são de todo mês. A próxima vez é a deste mês, se o
  gasto ainda não veio, ou a seguinte. O que a pessoa guardou fica na previsão, com o mês a
  que se refere (`domain.finance.piggy`).
- **Inflação pessoal:** 24 meses fechados, somados no banco (nada é decifrado), até o último
  mês com IPCA publicado. Precisa de gasto em todos os 24, senão um mês sem extrato pareceria
  economia (`domain.finance.inflation`). Só a data vai ao Banco Central.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.application.finance import forecasts, summary
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.budgets import MAX_AMOUNT
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.fixed_income import IPCA_START, InflationProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import Recurrence, occurrences
from carteira.domain.finance.inflation import (
    WINDOW,
    SpendingChange,
    change_pct,
    official_change,
    spending_changes,
)
from carteira.domain.finance.piggy import PiggyBank, needs_piggy_bank, piggy_bank

_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class PiggyView:
    forecast: forecasts.ForecastView
    bank: PiggyBank


def piggy_banks(fin: Finance, today: date) -> list[PiggyView]:
    """Do gasto mais perto ao mais longe."""
    now = YearMonth.from_date(today)
    views = forecasts.list_forecasts(fin)
    paid = forecasts.realized_in(fin, now, views)
    found = []
    for view in views:
        if not needs_piggy_bank(view.every):
            continue
        due = _next_due(view, today, paid=view.id in paid)
        if due is not None:
            bank = piggy_bank(view.amount, view.saved, saved_for=view.saved_for, due=due, now=now)
            found.append(PiggyView(view, bank))
    return sorted(found, key=lambda p: (p.bank.due, p.forecast.name.casefold()))


def _next_due(view: forecasts.ForecastView, today: date, *, paid: bool) -> YearMonth | None:
    start = YearMonth.from_date(today).next().first_day() if paid else today
    return forecasts.next_occurrence(view, start)


def save_piggy_bank(
    fin: Finance, forecast_id: uuid.UUID, amount: Decimal, due: YearMonth, today: date
) -> None:
    """Grava quanto já está guardado para o gasto de `due` (o total, não o acréscimo)."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.forecast(fin.user_id, forecast_id)
    if row is None:
        raise FinanceNotFoundError("Previsão não encontrada.")
    if not Decimal(0) <= amount <= MAX_AMOUNT or amount != amount.quantize(_CENT):
        raise InvalidFinanceInputError("Cofrinho: valor a partir de zero, até 2 casas.")
    end = None if row.end_month is None else YearMonth.from_date(row.end_month)
    rule = Recurrence(YearMonth.from_date(row.start_month), row.every_months, end)
    if (
        not needs_piggy_bank(row.every_months)
        or due < YearMonth.from_date(today)
        or not occurrences(rule, due, due)
    ):
        raise InvalidFinanceInputError("Cofrinho: esse gasto não acontece nesse mês.")
    row.saved_amount = amount
    row.saved_for = due.first_day()
    fin.audit.record(fin.user_id, "finance.piggy_bank_saved", "cofrinho")


@dataclass(frozen=True, slots=True)
class PersonalInflation:
    first: YearMonth  # os 12 meses de agora: de `first` a `last`
    last: YearMonth
    before: Decimal
    now: Decimal
    pct: Decimal
    ipca_pct: Decimal | None  # None = Banco Central desligado ou sem resposta
    categories: list[SpendingChange[uuid.UUID | None]]


def personal_inflation(
    fin: Finance, ipca: InflationProvider | None, today: date
) -> PersonalInflation | None:
    """`None` sem gasto em cada um dos 24 meses."""
    monthly: Mapping[YearMonth, Decimal] = (
        {} if ipca is None else ipca.monthly_ipca(IPCA_START, today)
    )
    last = YearMonth.from_date(today).previous()
    # O IPCA do mês sai por volta do dia 10 do seguinte: até lá, vale o mês anterior.
    if last not in monthly and last.previous() in monthly:
        last = last.previous()
    first = last.shift(1 - WINDOW)
    months = [first.shift(offset) for offset in range(-WINDOW, WINDOW)]
    table = summary.spending_by_month(fin, months)
    totals = [sum((values[i] for values in table.values()), Decimal(0)) for i in range(len(months))]
    if any(total <= 0 for total in totals):
        return None
    before, now = sum(totals[:WINDOW], Decimal(0)), sum(totals[WINDOW:], Decimal(0))
    pct = change_pct(before, now)
    if pct is None:  # nunca: todo mês tem gasto
        return None
    return PersonalInflation(
        first, last, before, now, pct, official_change(monthly, first), spending_changes(table)
    )
