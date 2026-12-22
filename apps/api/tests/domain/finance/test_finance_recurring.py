"""Lançamentos recorrentes: o dia de cada mês, a agenda e o que já veio no extrato."""

import time
import uuid
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.recurring import (
    ARRIVED_TOLERANCE,
    Arrived,
    Pending,
    RecurringRule,
    match_arrived,
    occurrence_date,
)

BANK, OTHER = uuid.uuid4(), uuid.uuid4()


def month(text: str) -> YearMonth:
    return YearMonth.parse(text)


# --- O dia de cada mês ----------------------------------------------------------------


def test_the_chosen_day_is_used_when_the_month_has_it() -> None:
    assert occurrence_date(month("2026-11"), 5) == date(2026, 11, 5)
    assert occurrence_date(month("2026-12"), 31) == date(2026, 12, 31)


def test_a_short_month_uses_its_last_day() -> None:
    assert occurrence_date(month("2026-02"), 31) == date(2026, 2, 28)
    assert occurrence_date(month("2028-02"), 30) == date(2028, 2, 29)  # bissexto
    assert occurrence_date(month("2026-04"), 31) == date(2026, 4, 30)


# --- A agenda --------------------------------------------------------------------------


def test_monthly_from_the_start_month() -> None:
    rule = RecurringRule(day=5, every=1, start=month("2026-10"))

    assert rule.months(month("2026-08"), month("2027-01")) == [
        month("2026-10"),
        month("2026-11"),
        month("2026-12"),
        month("2027-01"),
    ]


def test_every_three_months_counts_from_the_start_not_from_the_window() -> None:
    rule = RecurringRule(day=10, every=3, start=month("2026-01"))

    assert rule.months(month("2026-02"), month("2026-12")) == [
        month("2026-04"),
        month("2026-07"),
        month("2026-10"),
    ]


def test_the_end_month_is_the_last_one_that_happens() -> None:
    rule = RecurringRule(day=1, every=1, start=month("2026-01"), end=month("2026-03"))

    assert rule.months(month("2026-01"), month("2026-12")) == [
        month("2026-01"),
        month("2026-02"),
        month("2026-03"),
    ]


def test_on_gives_the_date_only_in_months_of_the_schedule() -> None:
    rule = RecurringRule(day=31, every=2, start=month("2026-01"))

    assert rule.on(month("2026-01")) == date(2026, 1, 31)
    assert rule.on(month("2026-02")) is None
    assert rule.on(month("2026-03")) == date(2026, 3, 31)
    assert rule.on(month("2025-12")) is None  # antes de começar


@pytest.mark.parametrize(
    ("day", "every", "end"),
    [(0, 1, None), (32, 1, None), (5, 0, None), (5, 61, None), (5, 1, "2025-12")],
)
def test_an_invalid_rule_is_refused(day: int, every: int, end: str | None) -> None:
    with pytest.raises(ValueError):  # noqa: PT011
        RecurringRule(
            day=day,
            every=every,
            start=month("2026-01"),
            end=None if end is None else month(end),
        )


# --- O que já veio no extrato -----------------------------------------------------------


def pending(amount: str, account: uuid.UUID = BANK) -> Pending:
    return Pending(uuid.uuid4(), account, Decimal(amount))


def arrived(amount: str, account: uuid.UUID = BANK) -> Arrived:
    return Arrived(uuid.uuid4(), account, Decimal(amount))


def test_a_close_amount_in_the_same_account_and_direction_arrived() -> None:
    rent = pending("-2000.00")
    row = arrived("-2050.00")  # 2,5% a mais

    assert match_arrived([rent], [row]) == {rent.key: row.key}


def test_other_account_other_direction_or_far_amount_did_not_arrive() -> None:
    rent = pending("-2000.00")

    assert match_arrived([rent], [arrived("-2000.00", OTHER)]) == {}
    assert match_arrived([rent], [arrived("2000.00")]) == {}
    assert match_arrived([rent], [arrived("-2500.00")]) == {}  # 25% a mais


def test_the_tolerance_edge_is_ten_percent() -> None:
    salary = pending("5000.00")
    edge, beyond = arrived("4500.00"), arrived("4499.99")

    assert match_arrived([salary], [edge]) == {salary.key: edge.key}
    assert match_arrived([salary], [beyond]) == {}


def test_the_closest_amount_wins_and_each_row_realizes_only_one() -> None:
    first, second = pending("-100.00"), pending("-100.00")
    near, far = arrived("-100.00"), arrived("-108.00")

    result = match_arrived([first, second], [far, near])

    assert len(result) == 2
    assert set(result.values()) == {near.key, far.key}
    assert len(set(result.values())) == 2


def test_with_one_row_for_two_pending_only_one_is_realized() -> None:
    first, second = pending("-100.00"), pending("-100.00")
    row = arrived("-100.00")

    assert list(match_arrived([first, second], [row]).values()) == [row.key]


@given(
    st.lists(st.integers(min_value=-5000, max_value=5000).filter(bool), max_size=6),
    st.lists(st.integers(min_value=-5000, max_value=5000).filter(bool), max_size=6),
)
def test_a_row_is_never_used_twice(expected: list[int], rows: list[int]) -> None:
    waiting = [pending(f"{value}.00") for value in expected]
    seen = [arrived(f"{value}.00") for value in rows]

    result = match_arrived(waiting, seen)

    assert len(set(result.values())) == len(result)
    assert set(result) <= {item.key for item in waiting}
    assert set(result.values()) <= {row.key for row in seen}


def _reference(waiting: list[Pending], seen: list[Arrived]) -> dict[uuid.UUID, uuid.UUID]:
    """O pareamento direto (todos os pares, do mais perto ao mais longe), para comparar."""
    pairs = sorted(
        (abs(row.amount - item.amount), i, j)
        for i, item in enumerate(waiting)
        for j, row in enumerate(seen)
        if row.account_id == item.account_id
        and (row.amount > 0) == (item.amount > 0)
        and abs(row.amount - item.amount) <= abs(item.amount) * ARRIVED_TOLERANCE
    )
    matched: dict[uuid.UUID, uuid.UUID] = {}
    used: set[int] = set()
    for _, i, j in pairs:
        if waiting[i].key in matched or j in used:
            continue
        matched[waiting[i].key] = seen[j].key
        used.add(j)
    return matched


_AMOUNT = st.integers(min_value=-300, max_value=300).filter(bool)
_ACCOUNT = st.sampled_from([BANK, OTHER])


@given(
    st.lists(st.tuples(_AMOUNT, _ACCOUNT), max_size=8),
    st.lists(st.tuples(_AMOUNT, _ACCOUNT), max_size=14),
)
def test_the_fast_matching_gives_the_same_pairs_as_trying_them_all(
    expected: list[tuple[int, uuid.UUID]], rows: list[tuple[int, uuid.UUID]]
) -> None:
    waiting = [
        Pending(uuid.UUID(int=i + 1), account, Decimal(v))
        for i, (v, account) in enumerate(expected)
    ]
    seen = [
        Arrived(uuid.UUID(int=1000 + j), account, Decimal(v)) for j, (v, account) in enumerate(rows)
    ]

    assert match_arrived(waiting, seen) == _reference(waiting, seen)


def test_many_models_against_a_month_full_of_equal_amounts_stays_fast() -> None:
    """200 modelos e 20 mil lançamentos iguais (um extrato hostil): não monta 4 milhões de pares."""
    waiting = [pending("-100.00") for _ in range(200)]
    seen = [arrived("-100.00") for _ in range(20_000)]

    started = time.perf_counter()
    result = match_arrived(waiting, seen)
    elapsed = time.perf_counter() - started

    assert len(result) == 200
    assert len(set(result.values())) == 200
    assert elapsed < 10
