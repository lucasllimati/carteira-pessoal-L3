"""Venda contra ter ficado: desdobramento, proventos de cada época e o que não conta."""

from datetime import date
from decimal import Decimal
from fractions import Fraction

from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import SaleResult
from carteira.domain.portfolio.unsold import if_not_sold

TODAY = date(2026, 6, 1)


def sale(quantity: str = "100", proceeds: str = "1000.00") -> SaleResult:
    return SaleResult(
        trade_date=date(2025, 1, 10),
        ticker="ITSA4",
        quantity=Decimal(quantity),
        proceeds=Money(Decimal(proceeds), Currency.BRL),
        cost_basis=Money(Decimal("800.00"), Currency.BRL),
    )


def test_what_the_shares_would_be_worth_with_the_lost_income() -> None:
    dividends = [
        (date(2025, 1, 10), Decimal(9)),  # data-ex no dia da venda: já era de quem vendeu
        (date(2025, 3, 1), Decimal("0.50")),  # 100 ações
        (date(2025, 8, 1), Decimal("0.10")),  # no dia do desdobramento: 200 ações
        (date(2026, 7, 1), Decimal(9)),  # ainda por vir
    ]
    splits = [(date(2024, 5, 1), Fraction(10)), (date(2025, 8, 1), Fraction(2))]

    found = if_not_sold(sale(), Decimal("6.00"), dividends, splits, today=TODAY)

    assert found.quantity_now == Decimal(200)
    assert found.value_now.amount == Decimal("1200.00")
    assert found.income.amount == Decimal("70.00")
    assert found.difference.amount == Decimal("270.00")


def test_a_fall_shows_that_selling_was_better() -> None:
    found = if_not_sold(sale(), Decimal("7.335"), [], [], today=TODAY)

    assert found.difference.amount == Decimal("-266.50")


def test_a_reverse_split_reduces_the_shares() -> None:
    splits = [(date(2025, 8, 1), Fraction(1, 10))]

    found = if_not_sold(sale(), Decimal("50.00"), [], splits, today=TODAY)

    assert (found.quantity_now, found.value_now.amount) == (Decimal(10), Decimal("500.00"))
