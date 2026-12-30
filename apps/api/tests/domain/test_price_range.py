"""Faixa de preço por janela (média, mínima e máxima dos fechamentos): contas, janelas e
quando a faixa é recusada (histórico curto, possível desdobramento)."""

from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.portfolio.price_range import (
    SPLIT_JUMP,
    WINDOWS,
    Unavailable,
    WindowRange,
    price_ranges,
)

TODAY = date(2026, 12, 23)


def days_ago(n: int) -> date:
    return TODAY - timedelta(days=n)


def flat(price: str, back_to: int = 130) -> dict[date, Decimal]:
    """Um fechamento por dia, de `back_to` dias atrás até ontem."""
    return {days_ago(n): Decimal(price) for n in range(1, back_to + 1)}


def by_days(ranges: list[WindowRange]) -> dict[int, WindowRange]:
    return {r.days: r for r in ranges}


def test_the_windows_come_in_order() -> None:
    assert [r.days for r in price_ranges(flat("10"), TODAY)] == [30, 60, 90, 120, 180, 365]
    assert WINDOWS == (30, 60, 90, 120, 180, 365)


def test_average_low_and_high_of_the_closes_in_the_window() -> None:
    closes = {
        days_ago(3): Decimal("10.00"),
        days_ago(2): Decimal("12.50"),
        days_ago(1): Decimal("11.00"),
        days_ago(40): Decimal("9.00"),  # fora da janela de 30 dias (e sem salto de 30%)
    }
    closes |= {days_ago(n): Decimal("11.00") for n in range(4, 31)}

    window = by_days(price_ranges(closes, TODAY))[30]

    assert window.unavailable is None
    assert window.low == Decimal("10.00")
    assert window.high == Decimal("12.50")
    assert window.low_date == days_ago(3)
    assert window.high_date == days_ago(2)
    assert window.sessions == 30
    # 27 fechamentos de 11 + 10 + 12,50 + 11 = 330,50 sobre 30 = 11,0166...: a média, não a
    # mediana (11) nem o ponto médio entre a mínima e a máxima (11,25).
    assert window.average == Decimal("11.02")


def test_the_average_is_rounded_half_even_to_cents() -> None:
    closes = {days_ago(n): Decimal("10") for n in range(1, 31)}
    closes[days_ago(1)] = Decimal(
        "10.15"
    )  # média = 10 + 0.15/30 = 10.005 -> 10.00 (meio para o par)

    assert by_days(price_ranges(closes, TODAY))[30].average == Decimal("10.00")


def test_today_and_the_future_are_not_part_of_the_window() -> None:
    closes = flat("10", 40)
    closes[TODAY] = Decimal("999")
    closes[TODAY + timedelta(days=1)] = Decimal("999")

    window = by_days(price_ranges(closes, TODAY))[30]

    assert window.high == Decimal("10")
    assert window.sessions == 30


def test_a_close_exactly_on_the_first_day_of_the_window_counts() -> None:
    closes = flat("10", 40)
    closes[days_ago(30)] = Decimal("9")  # primeiro dia da janela de 30 dias

    window = by_days(price_ranges(closes, TODAY))[30]

    assert window.low == Decimal("9")
    assert window.sessions == 30


def test_on_a_tie_the_most_recent_day_is_the_low_and_the_high() -> None:
    closes = flat("10", 40)
    closes[days_ago(5)] = Decimal("9")
    closes[days_ago(9)] = Decimal("9")
    closes[days_ago(7)] = Decimal("11")
    closes[days_ago(12)] = Decimal("11")

    window = by_days(price_ranges(closes, TODAY))[30]

    assert window.low_date == days_ago(5)
    assert window.high_date == days_ago(7)


def test_no_closes_at_all_is_no_data() -> None:
    assert {r.unavailable for r in price_ranges({}, TODAY)} == {Unavailable.NO_DATA}


def test_closes_only_older_than_every_window_are_no_data() -> None:
    old = {days_ago(n): Decimal("10") for n in range(400, 460)}

    assert {r.unavailable for r in price_ranges(old, TODAY)} == {Unavailable.NO_DATA}


def test_a_window_longer_than_the_history_is_refused() -> None:
    closes = flat("10", 70)  # 70 dias de histórico

    ranges = by_days(price_ranges(closes, TODAY))

    assert ranges[30].unavailable is None
    assert ranges[60].unavailable is None
    assert ranges[90].unavailable is Unavailable.SHORT_HISTORY
    assert ranges[120].unavailable is Unavailable.SHORT_HISTORY
    assert ranges[90].average is None
    assert ranges[90].sessions == 0


def test_a_week_of_slack_covers_weekends_and_holidays_at_the_start_of_the_window() -> None:
    closes = flat("10", 30 - 7)  # primeiro fechamento 23 dias atrás: justo dentro da folga

    assert by_days(price_ranges(closes, TODAY))[30].unavailable is None
    assert by_days(price_ranges(flat("10", 22), TODAY))[30].unavailable is Unavailable.SHORT_HISTORY


def weekdays(back_to: int, *, skip: range = range(0)) -> dict[date, Decimal]:
    """Um fechamento por dia de semana, menos os de `skip` (dias atrás)."""
    return {
        days_ago(n): Decimal(10)
        for n in range(1, back_to + 1)
        if days_ago(n).weekday() < 5 and n not in skip
    }


def test_a_hole_in_the_middle_of_the_window_refuses_it() -> None:
    # 60 dias: 41 pregões esperados; sem os de 10 a 40 dias atrás sobram menos de 70%
    ranges = by_days(price_ranges(weekdays(130, skip=range(10, 41)), TODAY))

    assert ranges[30].unavailable is Unavailable.FEW_SESSIONS
    assert ranges[60].unavailable is Unavailable.FEW_SESSIONS
    assert ranges[60].average is None
    assert ranges[120].unavailable is None  # ali o buraco é pequeno perto da janela


def test_a_normal_calendar_with_a_few_missing_days_is_enough() -> None:
    ranges = price_ranges(weekdays(375, skip=range(15, 19)), TODAY)

    assert [r.unavailable for r in ranges] == [None] * len(WINDOWS)


def test_a_jump_like_a_split_refuses_every_window_that_contains_it() -> None:
    closes = flat("20", 130)
    for n in range(1, 41):  # depois do pregão de 40 dias atrás, o preço caiu à metade
        closes[days_ago(n)] = Decimal("10")

    ranges = by_days(price_ranges(closes, TODAY))

    assert ranges[30].unavailable is None
    assert ranges[30].high == Decimal("10")
    for days in (60, 90, 120):
        assert ranges[days].unavailable is Unavailable.POSSIBLE_SPLIT


def test_a_reverse_split_is_detected_too() -> None:
    closes = flat("10", 375)
    for n in range(1, 20):
        closes[days_ago(n)] = Decimal("100")  # grupamento 10 para 1

    ranges = by_days(price_ranges(closes, TODAY))

    assert all(r.unavailable is Unavailable.POSSIBLE_SPLIT for r in ranges.values())


def test_the_jump_threshold_is_thirty_percent_in_one_session() -> None:
    assert Decimal("0.30") == SPLIT_JUMP
    for ratio, refused in (("0.71", False), ("0.70", True), ("1.29", False), ("1.30", True)):
        closes = flat("10", 40)
        for n in range(1, 11):
            closes[days_ago(n)] = Decimal("10") * Decimal(ratio)

        window = by_days(price_ranges(closes, TODAY))[30]

        assert (window.unavailable is Unavailable.POSSIBLE_SPLIT) is refused, ratio


def test_a_jump_just_before_the_window_starts_still_counts_for_that_window() -> None:
    # o pregão anterior à janela vale 20 e o primeiro dentro dela vale 10: o desdobramento
    # está na fronteira, então a janela não pode misturar os dois preços
    closes = {days_ago(n): Decimal("10") for n in range(1, 31)}
    closes[days_ago(31)] = Decimal("20")
    closes |= {days_ago(n): Decimal("20") for n in range(32, 131)}

    ranges = by_days(price_ranges(closes, TODAY))

    assert ranges[30].unavailable is Unavailable.POSSIBLE_SPLIT


def test_the_series_does_not_need_to_come_sorted() -> None:
    closes = flat("10", 40)
    closes[days_ago(2)] = Decimal("11")
    shuffled = dict(reversed(list(closes.items())))

    assert price_ranges(shuffled, TODAY) == price_ranges(closes, TODAY)


@st.composite
def calm_series(draw: st.DrawFn) -> dict[date, Decimal]:
    """Passeio aleatório sem saltos de 30% (fecha todas as janelas)."""
    price = Decimal(draw(st.integers(min_value=100, max_value=100_000))) / 100
    closes: dict[date, Decimal] = {}
    for n in range(130, 0, -1):
        if draw(st.integers(min_value=0, max_value=9)) < 8:  # alguns dias sem pregão
            closes[days_ago(n)] = price
        step = Decimal(draw(st.integers(min_value=-1000, max_value=1000))) / 10_000
        price = max(Decimal("0.01"), (price * (1 + step)).quantize(Decimal("0.01")))
    closes[days_ago(1)] = closes.get(days_ago(1), price)
    closes[days_ago(130)] = closes.get(days_ago(130), price)
    return closes


@given(calm_series())
def test_low_is_at_most_the_average_which_is_at_most_the_high(closes: dict[date, Decimal]) -> None:
    for window in price_ranges(closes, TODAY):
        if window.unavailable is None:
            assert window.low is not None
            assert window.high is not None
            assert window.average is not None
            assert window.low <= window.average + Decimal("0.005")
            assert window.average <= window.high + Decimal("0.005")
            assert window.sessions >= 1


@given(calm_series())
def test_a_longer_window_contains_the_range_of_a_shorter_one(closes: dict[date, Decimal]) -> None:
    ranges = [w for w in price_ranges(closes, TODAY) if w.unavailable is None]

    for shorter, longer in pairwise(ranges):
        assert longer.days > shorter.days
        assert longer.low is not None
        assert shorter.low is not None
        assert longer.high is not None
        assert shorter.high is not None
        assert longer.low <= shorter.low
        assert longer.high >= shorter.high
        assert longer.sessions >= shorter.sessions
