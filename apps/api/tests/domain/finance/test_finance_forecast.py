"""Previsão de gastos (Finanças F3b): recorrência, realizado x previsto e projeção."""

import itertools
import uuid
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import (
    Expected,
    Planned,
    Recurrence,
    Spending,
    first_negative,
    match_realized,
    occurrences,
    project,
    project_balance,
)

FOOD, CAR, HOME = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
JAN, FEB, MAR, DEC = YearMonth(2027, 1), YearMonth(2027, 2), YearMonth(2027, 3), YearMonth(2026, 12)


def test_monthly_repeats_every_month_from_the_anchor() -> None:
    rent = Recurrence(start=FEB, every=1)

    assert occurrences(rent, DEC, MAR) == [FEB, MAR]


def test_every_two_months_skips_the_months_in_between() -> None:
    gas = Recurrence(start=DEC, every=2)

    assert occurrences(gas, DEC, YearMonth(2027, 6)) == [
        DEC,
        FEB,
        YearMonth(2027, 4),
        YearMonth(2027, 6),
    ]


def test_yearly_happens_in_the_same_month_each_year_even_before_the_window() -> None:
    ipva = Recurrence(start=YearMonth(2020, 1), every=12)

    assert occurrences(ipva, DEC, YearMonth(2027, 12)) == [JAN]


def test_once_happens_only_in_its_month() -> None:
    school = Recurrence(start=FEB, every=None)

    assert occurrences(school, DEC, YearMonth(2027, 12)) == [FEB]
    assert occurrences(school, MAR, YearMonth(2027, 12)) == []


def test_the_end_month_is_the_last_one() -> None:
    gym = Recurrence(start=DEC, every=1, end=FEB)

    assert occurrences(gym, DEC, YearMonth(2027, 12)) == [DEC, JAN, FEB]


def test_a_bad_interval_is_refused() -> None:
    with pytest.raises(ValueError, match="every"):
        Recurrence(start=JAN, every=61)
    with pytest.raises(ValueError, match="end before start"):
        Recurrence(start=JAN, every=1, end=DEC)


@given(
    st.integers(min_value=0, max_value=200),
    st.integers(min_value=1, max_value=60),
    st.integers(min_value=0, max_value=200),
)
def test_occurrences_are_spaced_by_the_interval(start: int, every: int, first: int) -> None:
    base = YearMonth(2000, 1)
    found = occurrences(
        Recurrence(start=base.shift(start), every=every), base.shift(first), base.shift(first + 120)
    )

    gaps = {(b.year * 12 + b.month) - (a.year * 12 + a.month) for a, b in itertools.pairwise(found)}
    assert gaps <= {every}
    assert all(
        m.year * 12 + m.month >= base.shift(start).year * 12 + base.shift(start).month
        for m in found
    )


def test_a_spending_within_30_percent_in_the_category_realizes_the_forecast() -> None:
    gas, rent = uuid.uuid4(), uuid.uuid4()
    paid_gas, other = uuid.uuid4(), uuid.uuid4()

    matched = match_realized(
        [Expected(gas, HOME, Decimal("100.00")), Expected(rent, HOME, Decimal("2000.00"))],
        [Spending(paid_gas, HOME, Decimal("128.00")), Spending(other, FOOD, Decimal("2000.00"))],
    )

    assert matched == {gas: paid_gas}


def test_one_spending_realizes_only_one_forecast_and_the_closest_wins() -> None:
    first, second = uuid.uuid4(), uuid.uuid4()
    near, far = uuid.uuid4(), uuid.uuid4()

    matched = match_realized(
        [Expected(first, CAR, Decimal("100.00")), Expected(second, CAR, Decimal("100.00"))],
        [Spending(far, CAR, Decimal("125.00")), Spending(near, CAR, Decimal("101.00"))],
    )

    assert matched == {first: near, second: far}


def test_more_than_30_percent_away_stays_open() -> None:
    item = uuid.uuid4()

    assert (
        match_realized(
            [Expected(item, CAR, Decimal("100.00"))],
            [Spending(uuid.uuid4(), CAR, Decimal("130.01"))],
        )
        == {}
    )


def test_the_projection_sums_forecasts_and_installments_per_month_and_category() -> None:
    planned = [
        Planned(FOOD, Decimal("800.00"), Recurrence(start=DEC, every=1)),
        Planned(CAR, Decimal("1500.00"), Recurrence(start=JAN, every=12)),
    ]
    installments = [
        (JAN, HOME, Decimal("250.00")),
        (JAN, HOME, Decimal("50.00")),
        (YearMonth(2030, 1), HOME, Decimal(1)),
    ]

    months = project([DEC, JAN], planned, installments)

    assert [(m.month, m.forecast, m.installments) for m in months] == [
        (DEC, Decimal("800.00"), Decimal(0)),
        (JAN, Decimal("2300.00"), Decimal("300.00")),
    ]
    assert months[1].by_category == {
        FOOD: (Decimal("800.00"), Decimal(0)),
        CAR: (Decimal("1500.00"), Decimal(0)),
        HOME: (Decimal(0), Decimal("300.00")),
    }


def test_the_balance_walks_with_income_minus_the_bigger_of_average_and_committed() -> None:
    balances = project_balance(
        Decimal("1000.00"),
        income=Decimal("5000.00"),
        expense=Decimal("4000.00"),
        committed=[Decimal("3000.00"), Decimal("6500.00"), Decimal(0)],
    )

    # mês 1: +5000 - 4000 (a média passa o previsto); mês 2: +5000 - 6500 (o previsto passa).
    assert balances == [Decimal("2000.00"), Decimal("500.00"), Decimal("1500.00")]


def test_the_first_month_without_money_is_found() -> None:
    balances = project_balance(
        Decimal("100.00"), income=Decimal(0), expense=Decimal("60.00"), committed=[Decimal(0)] * 3
    )

    assert balances == [Decimal("40.00"), Decimal("-20.00"), Decimal("-80.00")]
    assert first_negative(balances) == 1
    assert first_negative([Decimal(1)]) is None
