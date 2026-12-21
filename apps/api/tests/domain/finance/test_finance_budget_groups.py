"""Grupos do orçamento por % da receita do mês (estilo AUVP; grupos e % da pessoa)."""

import uuid
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.finance.budget import BudgetStatus
from carteira.domain.finance.budget_groups import BudgetGroup, group_report

FIXED = BudgetGroup(uuid.uuid4(), "Custos fixos", Decimal(50))
FUN = BudgetGroup(uuid.uuid4(), "Prazeres", Decimal("10.5"))
RENT, MARKET, BAR, GIFT = (uuid.uuid4() for _ in range(4))
MEMBERS = {RENT: FIXED.id, MARKET: FIXED.id, BAR: FUN.id}


def test_each_group_gets_its_share_of_the_month_income() -> None:
    spent = {RENT: Decimal(2000), MARKET: Decimal(900), BAR: Decimal(600), GIFT: Decimal(80)}

    report = group_report(Decimal(6000), [FIXED, FUN], MEMBERS, spent)

    fixed, fun = report.lines
    assert (fixed.target, fixed.spent, fixed.remaining) == (
        Decimal("3000.00"),
        Decimal(2900),
        Decimal("100.00"),
    )
    assert fixed.status is BudgetStatus.WARN  # 96,7%
    assert (fun.target, fun.spent, fun.status) == (
        Decimal("630.00"),
        Decimal(600),
        BudgetStatus.WARN,
    )
    assert report.ungrouped == Decimal(80)
    assert report.allocated == Decimal("60.5")


def test_a_group_that_passes_its_share_is_over() -> None:
    report = group_report(Decimal(1000), [FUN], MEMBERS, {BAR: Decimal("105.01")})

    (fun,) = report.lines
    assert (fun.target, fun.remaining, fun.status) == (
        Decimal("105.00"),
        Decimal("-0.01"),
        BudgetStatus.OVER,
    )


def test_without_income_there_is_no_target_yet() -> None:
    report = group_report(Decimal(0), [FIXED, FUN], MEMBERS, {RENT: Decimal(100)})

    fixed, fun = report.lines
    assert (fixed.target, fixed.pct_used, fixed.status) == (None, None, BudgetStatus.NONE)
    assert (fun.target, fun.spent, fun.status) == (None, Decimal(0), BudgetStatus.OK)


def test_refunds_larger_than_the_spending_count_as_nothing() -> None:
    report = group_report(Decimal(1000), [FIXED], MEMBERS, {RENT: Decimal(-50)})

    assert report.lines[0].spent == Decimal(0)


@given(
    st.decimals(min_value=0, max_value=10**9, places=2),
    st.decimals(min_value="0.01", max_value=100, places=2),
    st.decimals(min_value=0, max_value=10**9, places=2),
)
def test_target_minus_spent_is_what_is_left(income: Decimal, pct: Decimal, used: Decimal) -> None:
    group = BudgetGroup(uuid.uuid4(), "G", pct)
    report = group_report(income, [group], {RENT: group.id}, {RENT: used})

    (line,) = report.lines
    if line.target is not None:
        assert line.remaining == line.target - line.spent
