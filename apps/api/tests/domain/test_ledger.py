from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import Split, Trade, TradeSide
from carteira.domain.money import Currency, Money

DAY = date(2026, 3, 2)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def make_trade(**overrides: object) -> Trade:
    values: dict[str, object] = {
        "trade_date": DAY,
        "ticker": "PETR4",
        "side": TradeSide.BUY,
        "quantity": Decimal("100"),
        "unit_price": brl("10.50"),
        "fees": brl("1.00"),
    }
    values.update(overrides)
    return Trade(**values)  # type: ignore[arg-type]


def test_gross_value_is_unit_price_times_quantity() -> None:
    assert make_trade().gross_value == brl("1050.00")


def test_ticker_is_normalized_to_uppercase_without_spaces() -> None:
    assert make_trade(ticker="  petr4 ").ticker == "PETR4"


@pytest.mark.parametrize("ticker", ["", "   "])
def test_rejects_empty_ticker(ticker: str) -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(ticker=ticker)


@pytest.mark.parametrize("quantity", ["0", "-1"])
def test_rejects_non_positive_quantity(quantity: str) -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(quantity=Decimal(quantity))


def test_rejects_quantity_that_is_not_decimal() -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(quantity=100)


def test_rejects_negative_unit_price() -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(unit_price=brl("-0.01"))


def test_rejects_negative_fees() -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(fees=brl("-1"))


def test_rejects_fees_in_other_currency() -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(fees=Money(Decimal("1"), Currency.USD))


@pytest.mark.parametrize("ratio", ["0", "-2"])
def test_split_rejects_non_positive_ratio(ratio: str) -> None:
    with pytest.raises(InvalidTransactionError):
        Split(ex_date=DAY, ticker="PETR4", ratio=Decimal(ratio))


def test_split_normalizes_ticker() -> None:
    assert Split(ex_date=DAY, ticker=" bbas3", ratio=Decimal("2")).ticker == "BBAS3"
