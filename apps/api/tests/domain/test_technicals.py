"""Indicadores do gráfico (ADR 0062), contra contas feitas à mão."""

from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.portfolio.technicals import MAX_POINTS, technical_chart

TODAY = date(2026, 12, 30)


def series(*prices: int) -> dict[date, Decimal]:
    """Um fechamento por dia, o último ontem."""
    first = TODAY - timedelta(days=len(prices))
    return {first + timedelta(days=i): Decimal(price) for i, price in enumerate(prices)}


def test_averages_wait_for_enough_sessions() -> None:
    points = technical_chart(series(*range(100, 125)), TODAY, 30).points
    assert len(points) == 25
    assert points[18].averages[0] is None
    assert points[19].averages[0] == Decimal("109.5")  # média de 100 a 119
    assert points[-1].averages == (Decimal("114.5"), None, None)


def test_the_warm_up_is_used_but_not_returned() -> None:
    points = technical_chart(series(*range(100, 160)), TODAY, 5).points
    assert len(points) == 5
    assert points[0].averages[0] is not None


def test_bands_are_two_deviations_away() -> None:
    last = technical_chart(series(*[9, 11] * 10), TODAY, 30).points[-1]
    assert (last.lower, last.averages[0], last.upper) == (Decimal(8), Decimal(10), Decimal(12))


def test_rsi_goes_from_zero_to_a_hundred() -> None:
    def last(*prices: int) -> Decimal | None:
        rsi = technical_chart(series(*prices), TODAY, 30).points[-1].rsi
        return None if rsi is None else round(rsi, 6)

    assert last(*range(100, 115)) == 100
    assert last(*range(115, 100, -1)) == 0
    assert last(*[100, 101] * 7, 100) == 50  # sete altas e sete quedas iguais
    assert last(*range(100, 114)) is None  # só 13 variações
    assert last(*[100] * 15) is None  # parado: não há força a medir


def test_a_jump_restarts_the_chart() -> None:
    closes = series(100, 101, 102, 50, 51)
    chart = technical_chart(closes, TODAY, 30)
    assert [point.close for point in chart.points] == [50, 51]
    assert chart.restarted_on == TODAY - timedelta(days=2)
    # O salto antes do período só encurta as médias: não há o que avisar.
    assert technical_chart(closes, TODAY, 1).restarted_on is None


def test_a_long_period_is_thinned_and_keeps_the_last() -> None:
    chart = technical_chart(series(*[100 + i % 7 for i in range(900)]), TODAY, 1095)
    assert len(chart.points) <= MAX_POINTS
    assert chart.points[-1].day == TODAY - timedelta(days=1)
    assert technical_chart({}, TODAY, 30).points == ()
