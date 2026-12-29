"""Ativo comparado: desdobramento não é queda e provento reinvestido conta (ADR 0015)."""

from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import quote_currency
from carteira.domain.portfolio.returns import total_return

D1, D2, D3 = date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 5)


def test_a_split_does_not_look_like_a_fall() -> None:
    closes = {D1: Decimal(100), D2: Decimal(50), D3: Decimal(55)}

    worth = total_return(closes, [(D2, Fraction(2))], [])

    assert worth == {D1: Decimal(100), D2: Decimal(100), D3: Decimal(110)}


def test_a_dividend_buys_more_shares_at_the_next_close() -> None:
    closes = {D1: Decimal(100), D2: Decimal(100), D3: Decimal(80)}

    # Data-ex num dia sem pregão: compra no fechamento seguinte.
    worth = total_return(closes, [], [(date(2026, 3, 4), Decimal(20))])

    assert worth[D3] == Decimal(100)


def test_split_and_dividend_on_the_same_day_use_the_new_share() -> None:
    closes = {D1: Decimal(100), D2: Decimal(45)}

    worth = total_return(closes, [(D2, Fraction(2))], [(D2, Decimal(5))])

    assert worth[D2].quantize(Decimal("0.0001")) == Decimal(100)


def test_what_came_before_the_first_close_does_not_count() -> None:
    worth = total_return({D2: Decimal(50)}, [(D1, Fraction(2))], [(D2, Decimal(5))])

    assert worth == {D2: Decimal(50)}


@pytest.mark.parametrize(
    ("code", "currency"),
    [("PETR4", "BRL"), ("mxrf11", "BRL"), ("AAPL34", "BRL"), ("AAPL", "USD"), ("BTC", "USD"),
     ("BRK-B", "USD"), ("VOO", "USD")],
)  # fmt: skip
def test_the_code_tells_the_currency(code: str, currency: str) -> None:
    assert quote_currency(code) is Currency(currency)
