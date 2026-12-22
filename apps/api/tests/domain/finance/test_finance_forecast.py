"""Previsão de gastos (Finanças F3b): recorrência, realizado x previsto e projeção."""

import itertools
import time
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
    cover,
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
        FOOD: (Decimal("800.00"), Decimal(0), Decimal(0)),
        CAR: (Decimal("1500.00"), Decimal(0), Decimal(0)),
        HOME: (Decimal(0), Decimal("300.00"), Decimal(0)),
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


def test_the_projection_adds_the_recurring_expenses_in_their_own_column() -> None:
    planned = [Planned(FOOD, Decimal("800.00"), Recurrence(start=DEC, every=1))]
    recurring = [
        (DEC, HOME, Decimal("1500.00")),
        (JAN, HOME, Decimal("1500.00")),
        (JAN, None, Decimal("90.00")),
        (YearMonth(2030, 1), HOME, Decimal(1)),
    ]

    months = project([DEC, JAN], planned, [], recurring)

    assert [(m.month, m.forecast, m.installments, m.recurring) for m in months] == [
        (DEC, Decimal("800.00"), Decimal(0), Decimal("1500.00")),
        (JAN, Decimal("800.00"), Decimal(0), Decimal("1590.00")),
    ]
    assert months[1].by_category == {
        FOOD: (Decimal("800.00"), Decimal(0), Decimal(0)),
        HOME: (Decimal(0), Decimal(0), Decimal("1500.00")),
        None: (Decimal(0), Decimal(0), Decimal("90.00")),
    }


def test_a_forecast_a_recurring_entry_covers_is_not_counted_in_that_month_only() -> None:
    rent = uuid.uuid4()
    planned = [Planned(HOME, Decimal("1500.00"), Recurrence(start=DEC, every=1), key=rent)]

    months = project(
        [DEC, JAN],
        planned,
        [],
        [(DEC, HOME, Decimal("1480.00"))],
        covered={(rent, DEC)},
    )

    # Dezembro conta só o recorrente; janeiro, sem recorrente, volta a contar a previsão.
    assert [(m.forecast, m.recurring) for m in months] == [
        (Decimal(0), Decimal("1480.00")),
        (Decimal("1500.00"), Decimal(0)),
    ]


def test_a_covered_mark_without_a_key_changes_nothing() -> None:
    planned = [Planned(HOME, Decimal("100.00"), Recurrence(start=DEC, every=1))]

    months = project([DEC], planned, [], [], covered={(uuid.uuid4(), DEC)})

    assert months[0].forecast == Decimal("100.00")


def test_a_recurring_entry_covers_a_forecast_of_the_same_category_within_30_percent() -> None:
    rent, entry = uuid.uuid4(), uuid.uuid4()

    assert cover(
        [Expected(rent, HOME, Decimal("1500.00"))], [Spending(entry, HOME, Decimal("1950.00"))]
    ) == {rent: entry}


def test_another_category_or_more_than_30_percent_away_is_not_covered() -> None:
    rent = uuid.uuid4()
    expected = [Expected(rent, HOME, Decimal("1000.00"))]

    assert cover(expected, [Spending(uuid.uuid4(), FOOD, Decimal("1000.00"))]) == {}
    assert cover(expected, [Spending(uuid.uuid4(), HOME, Decimal("1300.01"))]) == {}
    assert cover([], [Spending(uuid.uuid4(), HOME, Decimal("1.00"))]) == {}


def test_one_recurring_entry_covers_one_forecast_and_the_closest_wins() -> None:
    near_forecast, far_forecast, entry = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    covered = cover(
        [
            Expected(far_forecast, HOME, Decimal("1200.00")),
            Expected(near_forecast, HOME, Decimal("1490.00")),
        ],
        [Spending(entry, HOME, Decimal("1500.00"))],
    )

    assert covered == {near_forecast: entry}


@given(
    st.lists(st.tuples(st.integers(0, 2), st.integers(1, 3000)), min_size=0, max_size=8),
    st.lists(st.tuples(st.integers(0, 2), st.integers(1, 3000)), min_size=0, max_size=8),
)
def test_cover_is_the_same_pairing_as_match_realized_just_cheaper(
    forecasts: list[tuple[int, int]], entries: list[tuple[int, int]]
) -> None:
    categories = [FOOD, CAR, HOME]
    expected = [Expected(uuid.uuid4(), categories[c], Decimal(a)) for c, a in forecasts]
    spent = [Spending(uuid.uuid4(), categories[c], Decimal(a)) for c, a in entries]

    assert cover(expected, spent) == match_realized(expected, spent)


def test_cover_stays_fast_in_the_worst_case_the_limits_allow() -> None:
    """Caso hostil: 500 previsões (o teto) e 200 recorrentes (o teto), todos na mesma categoria e
    com valores parecidos, em cada um dos 12 meses da projeção (~1,2 milhão de comparações).
    Mede cerca de 1,6 s; o limite folgado só pega uma volta ao custo sem teto."""
    expected = [Expected(uuid.uuid4(), HOME, Decimal(1000 + i % 300)) for i in range(500)]
    spent = [Spending(uuid.uuid4(), HOME, Decimal(1000 + i % 300)) for i in range(200)]

    started = time.monotonic()
    for _ in range(12):
        covered = cover(expected, spent)
    elapsed = time.monotonic() - started

    assert len(covered) == 200  # um para um: cada recorrente cobre uma previsão
    assert elapsed < 8
