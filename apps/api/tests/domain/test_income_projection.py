"""Projeção dos proventos: normal, pessimista, eventual e a conferência com o real (ADR 0057)."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_projection import (
    AssetMonth,
    Basis,
    Projection,
    Upcoming,
    check_days,
    guess,
    histories,
    project_income,
)
from carteira.domain.income_shares import held_units, per_unit
from carteira.domain.ledger import LedgerEntry, Split, Trade, TradeSide
from carteira.domain.money import Currency, Money

TODAY = date(2026, 11, 16)
NOV = YearMonth(2026, 11)


def paid(day: date, amount: str, ticker: str = "ITSA4", kind: str = "dividendo") -> IncomeEvent:
    money = Money(Decimal(amount), Currency.BRL)
    return IncomeEvent(day, ticker, IncomeKind(kind), money)


def months(values: dict[tuple[int, int], str]) -> dict[YearMonth, Decimal]:
    return {YearMonth(*month): Decimal(value) for month, value in values.items()}


def monthly(start: YearMonth, values: Sequence[str]) -> dict[YearMonth, Decimal]:
    return {start.shift(i): Decimal(value) for i, value in enumerate(values)}


def project(
    events: list[IncomeEvent], now: dict[str, str], upcoming: Upcoming | None = None
) -> Projection:
    held = {ticker: Decimal(quantity) for ticker, quantity in now.items()}
    history = histories(events, [None] * len(events), held, TODAY)
    known = upcoming or Upcoming(events)
    return project_income(history, known, held, TODAY, received=events)[Currency.BRL]


def asset(found: Projection, month: YearMonth, ticker: str = "ITSA4") -> AssetMonth | None:
    chosen = next(m for m in found.months if m.month == month)
    return next((a for a in chosen.assets if a.ticker == ticker), None)


# --- a regra de um ativo


def test_a_monthly_payer_repeats_last_year_and_the_worst_of_three_years() -> None:
    history = monthly(YearMonth(2023, 12), ["0.08"] * 6 + ["0.07"] + ["0.09"] * 29)

    found = guess(history, YearMonth(2027, 3), NOV)

    assert found is not None
    assert (found.normal, found.low, found.eventual) == (Decimal("0.09"), Decimal("0.07"), 0)
    assert (found.basis, found.low_month) == (Basis.LAST_YEAR, YearMonth(2024, 6))


def test_the_worst_value_forgets_what_is_older_than_three_years() -> None:
    history = monthly(YearMonth(2023, 11), ["0.01"] + ["0.09"] * 36)

    found = guess(history, YearMonth(2027, 3), NOV)

    assert found is not None
    assert found.low == Decimal("0.09")


def test_the_part_above_twice_the_usual_is_eventual() -> None:
    history = monthly(YearMonth(2024, 12), ["1.00"] * 24) | months({(2025, 12): "3.00"})

    found = guess(history, YearMonth(2026, 12), NOV)

    assert found is not None
    assert (found.normal, found.eventual) == (Decimal(1), Decimal(2))


def test_three_payments_are_enough_to_see_one_out_of_pattern() -> None:
    history = months({(2025, 9): "0.05", (2026, 4): "0.90", (2026, 9): "0.05"})

    found = guess(history, YearMonth(2027, 4), NOV)

    assert found is not None
    assert (found.normal, found.eventual) == (Decimal("0.05"), Decimal("0.85"))


def test_a_big_payment_that_comes_every_year_is_usual() -> None:
    history = monthly(YearMonth(2024, 12), ["0.02"] * 24)
    history |= months({(2025, 3): "0.50", (2026, 3): "0.60"})

    found = guess(history, YearMonth(2027, 3), NOV)

    assert found is not None
    assert (found.normal, found.eventual) == (Decimal("0.60"), 0)


def test_a_month_that_only_paid_last_year_is_eventual() -> None:
    history = months({(2024, 3): "1", (2025, 3): "1", (2026, 3): "1", (2026, 7): "5"})

    once = guess(history, YearMonth(2027, 7), NOV)
    usual = guess(history, YearMonth(2027, 3), NOV)

    assert once is not None
    assert (once.normal, once.low, once.eventual, once.basis) == (0, 0, 5, Basis.EVENTUAL)
    assert usual is not None
    assert usual.normal == 1


def test_a_payment_that_moved_to_the_next_month_is_still_usual() -> None:
    history = months({(2025, 2): "1", (2026, 3): "2"})

    found = guess(history, YearMonth(2027, 3), NOV)

    assert found is not None
    assert (found.normal, found.low) == (2, 1)


def test_without_an_earlier_year_the_projection_says_so() -> None:
    found = guess(months({(2026, 3): "1"}), YearMonth(2027, 3), NOV)

    assert found is not None
    assert (found.normal, found.basis) == (1, Basis.ONCE)


def test_a_new_monthly_payer_repeats_the_recent_median() -> None:
    history = monthly(YearMonth(2026, 7), ["1", "2", "2", "3", "2"])

    found = guess(history, YearMonth(2027, 3), NOV)

    assert found is not None
    assert (found.normal, found.low, found.basis) == (2, 1, Basis.RECENT)


def test_who_does_not_pay_that_month_has_no_projection() -> None:
    assert guess(months({(2025, 3): "1", (2026, 3): "1"}), YearMonth(2027, 5), NOV) is None
    assert guess({}, YearMonth(2027, 5), NOV) is None


@given(st.lists(st.decimals("0.01", "50", places=2), min_size=1, max_size=48))
def test_the_worst_never_beats_the_normal(values: list[Decimal]) -> None:
    history = {NOV.shift(-i): value for i, value in enumerate(values)}

    for step in range(1, 13):
        found = guess(history, NOV.shift(step), NOV)
        if found is not None:
            assert 0 <= found.low <= found.normal
            assert found.eventual >= 0


# --- a carteira


def test_the_projection_repeats_the_last_year_for_what_is_still_held() -> None:
    events = [
        paid(date(2025, 12, 10), "10"),  # dezembro passado, ainda na carteira
        paid(date(2025, 12, 12), "99", "VENDIDO3"),  # não está mais na carteira
        paid(date(2026, 11, 3), "7"),  # novembro deste ano
        paid(date(2026, 12, 3), "50", kind="outro"),  # lançado, mas não se repete
    ]

    found = project(events, {"ITSA4": "100"})

    assert [m.month for m in found.months][:2] == [YearMonth(2026, 12), YearMonth(2027, 1)]
    assert len(found.months) == 12
    december = found.months[0]
    assert [a.ticker for a in december.assets] == ["ITSA4"]
    assert (december.total("recorded"), december.total("normal")) == (50, 50)
    november = asset(found, YearMonth(2027, 11))
    assert november is not None
    assert (november.normal, november.quantity) == (7, 100)


def test_recorded_estimated_and_announced_stay_apart_and_beat_the_projection() -> None:
    past = [paid(date(2026, 1, 20), "10")]
    upcoming = Upcoming(
        recorded=[paid(date(2027, 1, 5), "8")],
        estimated=[paid(date(2027, 1, 15), "5")],
        announced=[paid(date(2027, 1, 20), "2", kind="jcp")],
    )

    january = asset(project(past, {"ITSA4": "1"}, upcoming), YearMonth(2027, 1))

    assert january is not None
    assert (january.recorded, january.estimated, january.announced) == (8, 5, 2)
    assert (january.normal, january.low, january.eventual) == (15, 15, 0)


def test_what_is_certain_replaces_the_projection_even_when_smaller() -> None:
    upcoming = Upcoming(announced=[paid(date(2027, 1, 20), "7")])

    january = asset(
        project([paid(date(2026, 1, 20), "10")], {"ITSA4": "1"}, upcoming), YearMonth(2027, 1)
    )

    assert january is not None
    assert (january.normal, january.low, january.guessed) == (7, 7, 10)


def test_a_small_part_this_month_leaves_the_rest_projected() -> None:
    events = [paid(date(2025, 11, 10), "10"), paid(date(2026, 11, 5), "3")]

    found = project(events, {"ITSA4": "1"})

    assert [a.normal for a in found.this_month.assets] == [7]


def test_an_announcement_below_half_keeps_the_projection() -> None:
    upcoming = Upcoming(announced=[paid(date(2027, 1, 20), "4")])

    january = asset(
        project([paid(date(2026, 1, 20), "10")], {"ITSA4": "1"}, upcoming), YearMonth(2027, 1)
    )

    assert january is not None
    assert (january.announced, january.normal) == (4, 10)


def test_what_already_fell_this_month_replaces_the_projection() -> None:
    year = [paid(date(2025, 11, 10), "10"), paid(date(2025, 11, 10), "20", "TAEE11")]

    found = project([*year, paid(date(2026, 11, 5), "9")], {"ITSA4": "1", "TAEE11": "1"})

    # ITSA4 já pagou os 9 de novembro; de TAEE11 ainda se espera os 20.
    assert [(a.ticker, a.normal) for a in found.this_month.assets] == [("TAEE11", 20)]


def buy(day: date, quantity: str, ticker: str = "ITSA4") -> Trade:
    price, fees = Money(Decimal(10), Currency.BRL), Money(Decimal(0), Currency.BRL)
    return Trade(day, ticker, TradeSide.BUY, Decimal(quantity), price, fees)


def test_closed_months_sit_next_to_what_really_fell() -> None:
    entries: list[LedgerEntry] = [buy(date(2025, 1, 2), "10"), buy(date(2026, 9, 15), "10")]
    events = [
        paid(date(2025, 9, 10), "10"),
        paid(date(2025, 10, 10), "10"),
        paid(date(2026, 9, 10), "12"),
        paid(date(2026, 10, 10), "30"),
    ]
    now = {"ITSA4": Decimal(20)}
    history = histories(events, per_unit(events, entries), now, TODAY)

    found = project_income(
        history,
        Upcoming(events),
        now,
        TODAY,
        received=events,
        held_at=held_units(entries, check_days(history, TODAY)),
    )[Currency.BRL]

    checked = {m.month: [(a.normal, a.received) for a in m.assets] for m in found.checked}
    # Setembro com as 10 cotas da véspera; outubro já com 20: R$ 1,00 por cota em cada um.
    assert checked[YearMonth(2026, 9)] == [(10, 12)]
    assert checked[YearMonth(2026, 10)] == [(20, 30)]
    assert min(checked) == YearMonth(2026, 9)


def test_the_value_per_share_is_in_today_shares() -> None:
    entries: list[LedgerEntry] = [
        buy(date(2025, 1, 2), "10"),
        Split(date(2026, 6, 1), "ITSA4", 1, 2),
    ]
    before, after = paid(date(2026, 3, 10), "10"), paid(date(2026, 9, 10), "10")

    assert per_unit([before, after], entries) == [Decimal("0.5"), Decimal("0.5")]
    assert per_unit([paid(date(2026, 3, 10), "10", "FORA3")], entries) == [None]


@pytest.mark.parametrize("quantity", ["0", None])
def test_without_shares_today_only_what_is_certain_counts(quantity: str | None) -> None:
    now = {} if quantity is None else {"ITSA4": quantity}
    events = [paid(date(2025, 12, 10), "10"), paid(date(2026, 12, 10), "3")]

    december = asset(project(events, now), YearMonth(2026, 12))

    assert december is not None
    assert (december.recorded, december.normal) == (3, 3)
