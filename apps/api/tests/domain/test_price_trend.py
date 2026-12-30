"""Variação do preço por janela e os pontos do gráfico pequeno."""

from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.portfolio.price_range import Unavailable
from carteira.domain.portfolio.price_trend import (
    MAX_POINTS,
    TREND_WINDOWS,
    price_path,
    price_trend,
    volatility,
)

TODAY = date(2026, 12, 24)


def daily(days: int, price: str = "10") -> dict[date, Decimal]:
    return {TODAY - timedelta(days=n): Decimal(price) for n in range(1, days + 1)}


def test_each_window_compares_the_last_close_with_the_one_at_its_start() -> None:
    closes = daily(400)
    closes[TODAY - timedelta(days=1)] = Decimal(11)
    closes[TODAY - timedelta(days=30)] = Decimal("12.50")

    trend = price_trend(closes, TODAY, chart=30)

    assert trend is not None
    assert trend.last == (TODAY - timedelta(days=1), Decimal(11))
    changes = {change.days: change for change in trend.changes}
    assert tuple(changes) == TREND_WINDOWS
    assert changes[7].change_pct == Decimal("10.00")
    assert changes[30].change_pct == Decimal("-12.00")
    assert changes[30].since == TODAY - timedelta(days=30)


def test_a_window_that_starts_on_a_weekend_uses_the_session_before() -> None:
    closes = daily(40)
    for n in (30, 31):
        del closes[TODAY - timedelta(days=n)]
    closes[TODAY - timedelta(days=32)] = Decimal(8)

    trend = price_trend(closes, TODAY, chart=30)

    assert trend is not None
    month = next(c for c in trend.changes if c.days == 30)
    assert (month.since, month.change_pct) == (TODAY - timedelta(days=32), Decimal("25.00"))


def test_a_short_history_has_no_number_for_the_long_windows() -> None:
    trend = price_trend(daily(20), TODAY, chart=30)

    assert trend is not None
    reasons = {change.days: change.unavailable for change in trend.changes}
    assert reasons[7] is None
    assert reasons[30] is Unavailable.SHORT_HISTORY
    assert len(trend.points) == 20


def test_a_possible_split_refuses_only_the_windows_that_contain_it() -> None:
    closes = daily(400)
    for n in range(1, 21):
        closes[TODAY - timedelta(days=n)] = Decimal(5)  # desdobramento há 20 dias

    trend = price_trend(closes, TODAY, chart=30)

    assert trend is not None
    reasons = {change.days: change.unavailable for change in trend.changes}
    assert reasons[7] is None
    assert reasons[30] is Unavailable.POSSIBLE_SPLIT
    assert reasons[365] is Unavailable.POSSIBLE_SPLIT
    assert trend.points == ()


def test_the_chart_is_thinned_and_keeps_the_last_session() -> None:
    trend = price_trend(daily(400), TODAY, chart=365)

    assert trend is not None
    assert len(trend.points) <= MAX_POINTS
    assert trend.points[-1][0] == TODAY - timedelta(days=1)
    assert [day for day, _ in trend.points] == sorted(day for day, _ in trend.points)


def test_an_asset_that_stopped_trading_has_no_recent_change() -> None:
    closes = {TODAY - timedelta(days=n): Decimal(10) for n in range(20, 60)}

    trend = price_trend(closes, TODAY, chart=30)

    assert trend is not None
    reasons = {change.days: change.unavailable for change in trend.changes}
    assert reasons[7] is Unavailable.NO_DATA
    assert reasons[30] is None


def test_today_and_missing_prices_do_not_count() -> None:
    assert price_trend({TODAY: Decimal(10)}, TODAY, chart=30) is None
    assert price_trend({}, TODAY, chart=30) is None


def test_the_path_brings_each_window_and_more_detail_in_the_recent_days() -> None:
    closes = daily(400)
    closes[TODAY - timedelta(days=1)] = Decimal(12)
    closes[TODAY - timedelta(days=180)] = Decimal(8)

    path = price_path(closes, TODAY, (30, 180, 365))

    assert {c.days: c.change_pct for c in path.changes} == {
        30: Decimal("20.00"),
        180: Decimal("50.00"),
        365: Decimal("20.00"),
    }
    days = [day for day, _ in path.points]
    assert days == sorted(days)
    assert days[-1] == TODAY - timedelta(days=1)
    assert days[0] >= TODAY - timedelta(days=365)
    assert len([d for d in days if d >= TODAY - timedelta(days=90)]) == 90
    assert len([d for d in days if d < TODAY - timedelta(days=90)]) == 92


def test_the_path_without_closes_is_empty() -> None:
    path = price_path({}, TODAY, (30,))

    assert (path.changes, path.points) == ((), ())


def test_volatility_is_the_yearly_spread_of_the_daily_changes() -> None:
    """Sobe 1% e cai 1% dia sim, dia não: 1% por dia vira perto de 16% ao ano."""
    price, closes = Decimal(100), []
    for n in range(101):
        closes.append((TODAY - timedelta(days=200 - n), price))
        price *= Decimal("1.01") if n % 2 == 0 else Decimal("0.99")

    assert volatility(closes) == Decimal("15.95")
    assert volatility(closes[:60]) is None  # pouco histórico
    assert volatility([(day, Decimal(10)) for day, _ in closes]) == Decimal("0.00")
