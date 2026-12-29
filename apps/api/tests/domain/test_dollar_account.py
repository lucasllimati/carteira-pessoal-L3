"""Conta em dólar: o custo da conversão, o saldo e o resultado que fecha."""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.portfolio.dollar_account import (
    Conversion,
    ConversionSide,
    Move,
    balance,
    result,
)

BUY, SELL = ConversionSide.BUY, ConversionSide.SELL
D = Decimal
DAY = date(2026, 12, 10)


def test_what_a_purchase_cost_over_the_official_rate() -> None:
    one = Conversion(DAY, BUY, D("5600"), D("1000"), D("60"), D("50"))
    assert (one.paid_rate, one.cost(D("5.40")), one.spread(D("5.40"))) == (D("5.6"), 200, 90)


def test_what_the_way_back_cost() -> None:
    # 1.000 dólares valiam 5.400 e chegaram 5.300: 20 de IOF, 30 de taxa, 50 de câmbio.
    one = Conversion(DAY, SELL, D("5300"), D("1000"), D("20"), D("30"))
    assert (one.cost(D("5.40")), one.spread(D("5.40"))) == (100, 50)


def test_a_better_rate_than_the_official_is_a_negative_cost() -> None:
    assert Conversion(DAY, BUY, D("5300"), D("1000")).cost(D("5.40")) == -100


@pytest.mark.parametrize(
    ("brl", "usd", "iof", "fee"),
    [("0", "1", "0", "0"), ("1", "0", "0", "0"), ("10", "1", "-1", "0"), ("10", "1", "6", "4")],
)
def test_impossible_amounts(brl: str, usd: str, iof: str, fee: str) -> None:
    with pytest.raises(InvalidTransactionError):
        Conversion(DAY, BUY, D(brl), D(usd), D(iof), D(fee))


def test_the_balance_and_the_worst_day() -> None:
    first = Conversion(date(2026, 1, 10), BUY, D("500"), D("100"))
    late = Conversion(date(2026, 3, 1), BUY, D("500"), D("100"))
    moves = [Move(date(2026, 1, 10), D("-80")), Move(date(2026, 2, 1), D("-50"))]
    found = balance([first, late], moves)
    assert (found.usd, found.missing) == (70, 30)
    # Compra e conversão no mesmo dia: a ordem não importa.
    assert balance([first], moves[:1]).missing == 0


MONEY = st.decimals("1", "100000", places=2)
RATE = st.decimals("1", "9", places=4)


@given(
    st.lists(st.tuples(st.sampled_from(ConversionSide), MONEY, MONEY, RATE), max_size=8),
    st.decimals("0", "1000000", places=2),
    RATE,
)
def test_the_result_always_adds_up(
    items: list[tuple[ConversionSide, Decimal, Decimal, Decimal]], worth: Decimal, rate: Decimal
) -> None:
    rows = [(Conversion(DAY, side, brl, usd), official) for side, brl, usd, official in items]
    found = result(rows, worth, rate)
    assert found.total == found.asset + found.dollar - found.costs == found.worth - found.put_in
    # O pedaço do dólar é mesmo o quanto o oficial andou, a menos de centavos de arredondamento.
    moved = sum((c.signed_usd * (rate - official) for c, official in rows), D(0))
    assert abs(found.dollar - moved) <= D("0.01") * (len(rows) + 2)
