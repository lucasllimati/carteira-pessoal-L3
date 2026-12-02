"""Orçamento e gasto (Finanças F3): valor do mês, situação e linhas do mês."""

import uuid
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.budget import BudgetStatus, budget_for, budget_lines, status_of

FOOD, HOME, FUN = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
NOV, DEC = YearMonth(2026, 11), YearMonth(2026, 12)


def test_the_month_exception_wins_over_the_default() -> None:
    defaults = {FUN: Decimal(300)}
    overrides = {(FUN, DEC): Decimal(900)}

    assert budget_for(FUN, NOV, defaults, overrides) == Decimal(300)
    assert budget_for(FUN, DEC, defaults, overrides) == Decimal(900)
    assert budget_for(HOME, DEC, defaults, overrides) is None


def test_status_warns_at_80_percent_and_is_over_only_above_100() -> None:
    assert status_of(Decimal(79), Decimal(100)) is BudgetStatus.OK
    assert status_of(Decimal(80), Decimal(100)) is BudgetStatus.WARN
    assert status_of(Decimal(100), Decimal(100)) is BudgetStatus.WARN
    assert status_of(Decimal("100.01"), Decimal(100)) is BudgetStatus.OVER


def test_lines_bring_remaining_and_percent_and_list_spending_without_budget() -> None:
    lines = budget_lines(
        spent={FOOD: Decimal("450.00"), FUN: Decimal("120.00")},
        budgets={FOOD: Decimal("500.00"), HOME: Decimal("2000.00")},
    )

    by = {line.category_id: line for line in lines}
    assert (by[FOOD].remaining, by[FOOD].pct_used, by[FOOD].status) == (
        Decimal("50.00"),
        Decimal("90.0"),
        BudgetStatus.WARN,
    )
    assert (by[HOME].spent, by[HOME].remaining, by[HOME].status) == (
        Decimal(0),
        Decimal("2000.00"),
        BudgetStatus.OK,
    )
    assert (by[FUN].budget, by[FUN].status) == (None, BudgetStatus.NONE)


def test_a_refund_bigger_than_the_spending_counts_as_nothing_spent() -> None:
    [line] = budget_lines(spent={FOOD: Decimal("-30.00")}, budgets={FOOD: Decimal(100)})

    assert (line.spent, line.remaining, line.status) == (Decimal(0), Decimal(100), BudgetStatus.OK)


@given(
    st.decimals(min_value=0, max_value=10**9, places=2),
    st.decimals(min_value="0.01", max_value=10**9, places=2),
)
def test_remaining_plus_spent_is_the_budget(spent: Decimal, budget: Decimal) -> None:
    [line] = budget_lines(spent={FOOD: spent}, budgets={FOOD: budget})

    assert line.remaining + line.spent == budget


def test_the_status_follows_the_percent_shown() -> None:
    # 79,96 de 100 aparece como 80,0%: já é aviso.
    [line] = budget_lines(spent={FOOD: Decimal("79.96")}, budgets={FOOD: Decimal(100)})

    assert (line.pct_used, line.status) == (Decimal("80.0"), BudgetStatus.WARN)
