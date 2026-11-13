from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.errors import (
    CurrencyMismatchError,
    InsufficientPositionError,
    InvalidTransactionError,
)
from carteira.domain.ledger import Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import Position, build_portfolio

D1 = date(2026, 3, 2)
D2 = date(2026, 3, 3)
D3 = date(2026, 3, 4)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def trade(
    side: TradeSide, day: date, ticker: str, quantity: str, price: str, *, fees: str = "0"
) -> Trade:
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=brl(price),
        fees=brl(fees),
    )


def buy(day: date, ticker: str, quantity: str, price: str, fees: str = "0") -> Trade:
    return trade(TradeSide.BUY, day, ticker, quantity, price, fees=fees)


def sell(day: date, ticker: str, quantity: str, price: str, fees: str = "0") -> Trade:
    return trade(TradeSide.SELL, day, ticker, quantity, price, fees=fees)


def test_buys_accumulate_quantity_and_cost_including_fees() -> None:
    state = build_portfolio(
        [buy(D1, "PETR4", "100", "10.00", "5.00"), buy(D2, "PETR4", "100", "12.00", "5.00")]
    )

    position = state.positions["PETR4"]
    assert position.quantity == Decimal("200")
    assert position.total_cost == brl("2210.00")
    assert position.average_cost == brl("11.05")


def test_partial_sale_keeps_average_cost_and_reports_result() -> None:
    state = build_portfolio(
        [buy(D1, "PETR4", "100", "10.00", "10.00"), sell(D2, "PETR4", "40", "15.00", "4.00")]
    )

    position = state.positions["PETR4"]
    assert position.quantity == Decimal("60")
    assert position.average_cost == brl("10.10")
    (sale,) = state.realized
    assert sale.trade_date == D2
    assert sale.quantity == Decimal("40")
    assert sale.proceeds == brl("596.00")
    assert sale.cost_basis == brl("404.00")
    assert sale.profit == brl("192.00")


def test_selling_everything_closes_the_position() -> None:
    state = build_portfolio([buy(D1, "PETR4", "100", "10.00"), sell(D2, "PETR4", "100", "9.00")])

    assert "PETR4" not in state.positions
    assert state.realized[0].profit == brl("-100.00")


def test_selling_more_than_held_raises() -> None:
    with pytest.raises(InsufficientPositionError):
        build_portfolio([buy(D1, "PETR4", "10", "10.00"), sell(D2, "PETR4", "11", "10.00")])


def test_selling_without_position_raises() -> None:
    with pytest.raises(InsufficientPositionError):
        build_portfolio([sell(D1, "PETR4", "1", "10.00")])


def test_entries_are_processed_in_date_order() -> None:
    state = build_portfolio([sell(D2, "PETR4", "50", "12.00"), buy(D1, "PETR4", "100", "10.00")])

    assert state.positions["PETR4"].quantity == Decimal("50")


def test_split_multiplies_quantity_and_keeps_total_cost() -> None:
    state = build_portfolio(
        [buy(D1, "PETR4", "100", "10.00"), Split(ex_date=D2, ticker="PETR4", ratio=Decimal("2"))]
    )

    position = state.positions["PETR4"]
    assert position.quantity == Decimal("200")
    assert position.total_cost == brl("1000.00")
    assert position.average_cost == brl("5.00")


def test_reverse_split_divides_quantity() -> None:
    state = build_portfolio(
        [buy(D1, "MGLU3", "100", "2.00"), Split(ex_date=D2, ticker="MGLU3", ratio=Decimal("0.1"))]
    )

    position = state.positions["MGLU3"]
    assert position.quantity == Decimal("10")
    assert position.average_cost == brl("20.00")


def test_split_applies_before_trades_on_its_ex_date() -> None:
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            sell(D2, "PETR4", "200", "6.00"),
            Split(ex_date=D2, ticker="PETR4", ratio=Decimal("2")),
        ]
    )

    assert "PETR4" not in state.positions
    assert state.realized[0].cost_basis == brl("1000.00")


def test_split_without_position_is_ignored() -> None:
    state = build_portfolio([Split(ex_date=D1, ticker="PETR4", ratio=Decimal("2"))])

    assert state.positions == {}


def test_positions_are_independent_per_ticker() -> None:
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            buy(D1, "VALE3", "10", "60.00"),
            sell(D3, "PETR4", "100", "11.00"),
        ]
    )

    assert set(state.positions) == {"VALE3"}
    assert state.positions["VALE3"].total_cost == brl("600.00")


def test_mixing_currencies_for_the_same_ticker_raises() -> None:
    usd_buy = Trade(
        trade_date=D2,
        ticker="PETR4",
        side=TradeSide.BUY,
        quantity=Decimal("1"),
        unit_price=Money(Decimal("2"), Currency.USD),
        fees=Money(Decimal("0"), Currency.USD),
    )

    with pytest.raises(CurrencyMismatchError):
        build_portfolio([buy(D1, "PETR4", "1", "10.00"), usd_buy])


def test_selling_in_another_currency_than_the_position_raises() -> None:
    usd_sell = Trade(
        trade_date=D2,
        ticker="PETR4",
        side=TradeSide.SELL,
        quantity=Decimal("1"),
        unit_price=Money(Decimal("2"), Currency.USD),
        fees=Money(Decimal("0"), Currency.USD),
    )

    with pytest.raises(CurrencyMismatchError):
        build_portfolio([buy(D1, "PETR4", "1", "10.00"), usd_sell])


@pytest.mark.parametrize("quantity", ["0", "-1"])
def test_position_requires_positive_quantity(quantity: str) -> None:
    with pytest.raises(InvalidTransactionError):
        Position("PETR4", Decimal(quantity), brl("10.00"))
