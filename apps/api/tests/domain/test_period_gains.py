"""Ganho em reais por mês e por ano: valorização, vendas e proventos, sem contar aporte."""

from datetime import date
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.returns import Flows, monthly_gains, yearly_gains
from carteira.domain.portfolio.value_history import ValuePoint

BRL = Currency.BRL
ZERO = Decimal(0)


def point(day: date, market: str, income: str = "0") -> ValuePoint:
    def money(value: str) -> Money:
        return Money(Decimal(value), BRL)

    return ValuePoint(day, BRL, money(market), money(market), money(income), 0)


def buy(amount: str) -> Flows:
    return Flows(Decimal(amount), ZERO)


def sell(amount: str) -> Flows:
    return Flows(ZERO, Decimal(amount))


def months(points: list[ValuePoint], flows: dict[date, Flows]) -> list[tuple[str, str, str]]:
    return [
        (str(g.month), f"{g.gain:.2f}", f"{g.income:.2f}") for g in monthly_gains(points, flows)
    ]


def test_a_contribution_is_not_a_gain() -> None:
    points = [point(date(2026, 1, 5), "1000"), point(date(2026, 1, 20), "3000")]
    flows = {date(2026, 1, 5): buy("1000"), date(2026, 1, 20): buy("2000")}

    assert months(points, flows) == [("2026-01", "0.00", "0.00")]


def test_price_change_sales_and_income_add_up_month_by_month() -> None:
    points = [
        point(date(2026, 1, 5), "1000"),
        point(date(2026, 1, 30), "1100"),  # subiu 100
        point(date(2026, 2, 10), "600", income="15"),  # vendeu 550 (ganho 50) e recebeu 15
        point(date(2026, 2, 27), "570", income="15"),  # caiu 30
    ]
    flows = {date(2026, 1, 5): buy("1000"), date(2026, 2, 10): sell("550")}

    assert months(points, flows) == [
        ("2026-01", "100.00", "0.00"),
        ("2026-02", "35.00", "15.00"),
    ]


def test_the_first_point_is_the_starting_value_not_a_gain() -> None:
    points = [point(date(2026, 3, 2), "5000"), point(date(2026, 3, 3), "5000")]

    assert months(points, {date(2026, 3, 2): buy("5000")}) == [("2026-03", "0.00", "0.00")]


def test_years_sum_their_months() -> None:
    points = [
        point(date(2025, 12, 1), "1000"),
        point(date(2025, 12, 31), "1200"),
        point(date(2026, 1, 31), "1150", income="40"),
    ]

    gains = yearly_gains(points, {date(2025, 12, 1): buy("1000")})

    assert [(g.year, f"{g.gain:.2f}", f"{g.income:.2f}") for g in gains] == [
        (2025, "200.00", "0.00"),
        (2026, "-10.00", "40.00"),
    ]


def test_without_any_value_there_is_no_gain() -> None:
    assert monthly_gains([point(date(2026, 1, 5), "0")], {}) == []


def test_a_month_without_points_is_left_out() -> None:
    points = [point(date(2026, 1, 30), "100"), point(date(2026, 3, 2), "120")]

    assert [g.month for g in monthly_gains(points, {date(2026, 1, 30): buy("100")})] == [
        YearMonth(2026, 1),
        YearMonth(2026, 3),
    ]
