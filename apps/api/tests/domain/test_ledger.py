from datetime import date, datetime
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


def make_split(**overrides: object) -> Split:
    values: dict[str, object] = {
        "ex_date": DAY,
        "ticker": "PETR4",
        "from_quantity": 1,
        "to_quantity": 2,
    }
    values.update(overrides)
    return Split(**values)  # type: ignore[arg-type]


def test_gross_value_is_unit_price_times_quantity() -> None:
    assert make_trade().gross_value == brl("1050.00")


def test_ticker_is_normalized_to_uppercase_without_spaces() -> None:
    assert make_trade(ticker="  petr4 ").ticker == "PETR4"


@pytest.mark.parametrize("ticker", ["", "   "])
def test_rejects_empty_ticker(ticker: str) -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(ticker=ticker)


@pytest.mark.parametrize(("raw", "expected"), [("buy", TradeSide.BUY), ("sell", TradeSide.SELL)])
def test_side_given_as_string_is_coerced_to_enum(raw: str, expected: TradeSide) -> None:
    assert make_trade(side=raw).side is expected


def test_rejects_unknown_side() -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(side="short")


def test_rejects_datetime_as_trade_date() -> None:
    with pytest.raises(InvalidTransactionError):
        make_trade(trade_date=datetime(2026, 3, 2, 10, 0))  # noqa: DTZ001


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


def test_split_normalizes_ticker() -> None:
    assert make_split(ticker=" bbas3").ticker == "BBAS3"


@pytest.mark.parametrize(
    ("from_quantity", "to_quantity"),
    [(0, 2), (1, 0), (-1, 2), (2, 2), (True, 2), (1, Decimal("2")), (1.0, 2)],
)
def test_split_rejects_invalid_quantities(from_quantity: object, to_quantity: object) -> None:
    with pytest.raises(InvalidTransactionError):
        make_split(from_quantity=from_quantity, to_quantity=to_quantity)


def test_split_rejects_datetime_as_ex_date() -> None:
    with pytest.raises(InvalidTransactionError):
        make_split(ex_date=datetime(2026, 3, 2, 10, 0))  # noqa: DTZ001
