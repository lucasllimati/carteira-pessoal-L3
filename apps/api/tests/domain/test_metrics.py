"""Métricas da posição: resultado com proventos, preço teto e sugestão pelo Bazin."""

from datetime import date
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.metrics import (
    bazin_ceiling,
    ceiling_gap_pct,
    dividends_per_share,
    total_return,
)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def dividend(day: date, amount: str, quantity: str | None = None) -> IncomeEvent:
    return IncomeEvent(
        pay_date=day,
        ticker="ITSA4",
        kind=IncomeKind.DIVIDEND,
        amount=brl(amount),
        quantity=None if quantity is None else Decimal(quantity),
    )


def test_total_return_adds_the_income_to_the_market_gain() -> None:
    result, pct = total_return(brl("1200"), brl("1000"), brl("50"))

    assert (result, pct) == (brl("250"), Decimal(25))


def test_total_return_without_cost_has_no_percentage() -> None:
    assert total_return(brl("10"), brl("0"), brl("1"))[1] is None


def test_distance_to_the_ceiling_price() -> None:
    assert ceiling_gap_pct(brl("20"), brl("15")) == Decimal(25)  # 25% abaixo do teto
    assert ceiling_gap_pct(brl("20"), brl("25")) == Decimal(-25)  # acima do teto
    assert ceiling_gap_pct(brl("20"), Money(Decimal(15), Currency.USD)) is None


def test_dividends_per_share_use_the_quantity_of_each_payment() -> None:
    events = [
        dividend(date(2025, 12, 15), "10", quantity="100"),  # 0,10 por ação
        dividend(date(2026, 6, 15), "30", quantity="200"),  # 0,15
        dividend(date(2026, 9, 15), "20"),  # sem quantidade: usa a atual (200) → 0,10
        dividend(date(2024, 1, 15), "99", quantity="1"),  # fora da janela
    ]

    assert dividends_per_share(events, since=date(2025, 12, 1), quantity_now=Decimal(200)) == (
        Decimal("0.35")
    )


def test_bazin_ceiling_is_the_dividend_over_six_percent() -> None:
    assert bazin_ceiling(Decimal("1.2")) == Decimal(20)
    assert bazin_ceiling(Decimal("1.2"), yield_pct=Decimal(8)) == Decimal(15)
    assert bazin_ceiling(Decimal(0)) is None
