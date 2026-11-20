from datetime import date
from decimal import Context, Decimal, localcontext

import pytest

from carteira.domain.errors import (
    CurrencyMismatchError,
    InsufficientPositionError,
    InvalidTransactionError,
    UnsupportedOperationError,
)
from carteira.domain.ledger import Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import (
    PortfolioState,
    Position,
    build_portfolio,
    positions_at,
)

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


def split(day: date, ticker: str, from_quantity: int, to_quantity: int) -> Split:
    return Split(ex_date=day, ticker=ticker, from_quantity=from_quantity, to_quantity=to_quantity)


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


def test_sale_with_fees_above_gross_value_has_negative_proceeds() -> None:
    state = build_portfolio(
        [buy(D1, "OIBR3", "10", "0.10"), sell(D2, "OIBR3", "10", "0.10", fees="2.00")]
    )

    sale = state.realized[0]
    assert sale.proceeds == brl("-1.00")
    assert sale.profit == brl("-2.00")


def test_reopening_after_closing_starts_a_new_average_cost() -> None:
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            sell(D2, "PETR4", "100", "12.00"),
            buy(D3, "PETR4", "10", "30.00"),
        ]
    )

    assert state.positions["PETR4"].average_cost == brl("30.00")


def test_selling_more_than_held_raises_without_values_in_message() -> None:
    with pytest.raises(InsufficientPositionError) as excinfo:
        build_portfolio([buy(D1, "PETR4", "10", "10.00"), sell(D2, "PETR4", "11", "10.00")])

    error = excinfo.value
    assert error.ticker == "PETR4"
    assert error.requested == Decimal("11")
    assert error.held == Decimal("10")
    assert not any(char.isdigit() for char in str(error).replace("PETR4", ""))


def test_selling_without_position_raises() -> None:
    with pytest.raises(InsufficientPositionError) as excinfo:
        build_portfolio([sell(D1, "PETR4", "1", "10.00")])

    assert excinfo.value.held == Decimal(0)


def test_entries_are_processed_in_date_order() -> None:
    state = build_portfolio([sell(D2, "PETR4", "50", "12.00"), buy(D1, "PETR4", "100", "10.00")])

    assert state.positions["PETR4"].quantity == Decimal("50")


def test_same_day_buy_and_sell_of_same_ticker_is_rejected() -> None:
    with pytest.raises(UnsupportedOperationError) as excinfo:
        build_portfolio(
            [
                buy(D1, "PETR4", "100", "10.00"),
                buy(D2, "PETR4", "100", "20.00"),
                sell(D2, "PETR4", "100", "21.00"),
            ]
        )

    assert excinfo.value.ticker == "PETR4"
    assert excinfo.value.trade_date == D2


def test_same_day_buy_and_sell_of_different_tickers_is_allowed() -> None:
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            sell(D2, "PETR4", "100", "11.00"),
            buy(D2, "VALE3", "10", "60.00"),
        ]
    )

    assert set(state.positions) == {"VALE3"}


def test_split_multiplies_quantity_and_keeps_total_cost() -> None:
    state = build_portfolio([buy(D1, "PETR4", "100", "10.00"), split(D2, "PETR4", 1, 2)])

    position = state.positions["PETR4"]
    assert position.quantity == Decimal("200")
    assert position.total_cost == brl("1000.00")
    assert position.average_cost == brl("5.00")


def test_reverse_split_divides_quantity() -> None:
    state = build_portfolio([buy(D1, "MGLU3", "100", "2.00"), split(D2, "MGLU3", 10, 1)])

    position = state.positions["MGLU3"]
    assert position.quantity == Decimal("10")
    assert position.average_cost == brl("20.00")


def test_reverse_split_three_to_one_is_exact_and_can_be_fully_sold() -> None:
    state = build_portfolio(
        [
            buy(D1, "IRBR3", "300", "1.00"),
            split(D2, "IRBR3", 3, 1),
            sell(D3, "IRBR3", "100", "4.00"),
        ]
    )

    assert "IRBR3" not in state.positions
    assert state.realized[0].cost_basis == brl("300.00")


def test_split_applies_before_trades_on_its_ex_date() -> None:
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            sell(D2, "PETR4", "200", "6.00"),
            split(D2, "PETR4", 1, 2),
        ]
    )

    assert "PETR4" not in state.positions
    assert state.realized[0].cost_basis == brl("1000.00")


def test_buy_on_ex_date_is_not_multiplied_by_the_split() -> None:
    state = build_portfolio(
        [buy(D1, "PETR4", "100", "10.00"), split(D2, "PETR4", 1, 2), buy(D2, "PETR4", "50", "5.00")]
    )

    assert state.positions["PETR4"].quantity == Decimal("250")


def test_split_without_position_is_ignored() -> None:
    state = build_portfolio([split(D1, "PETR4", 1, 2)])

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


def test_result_does_not_depend_on_the_callers_decimal_context() -> None:
    entries = [buy(D1, "PETR4", "3", "333.33", "0.01"), sell(D2, "PETR4", "1", "400.00")]
    expected = build_portfolio(entries)

    with localcontext(Context(prec=4)):
        actual = build_portfolio(entries)

    assert actual.positions["PETR4"].total_cost == expected.positions["PETR4"].total_cost
    assert actual.realized == expected.realized


def test_portfolio_state_is_hashable_and_isolated_from_the_input_mapping() -> None:
    positions = {"PETR4": Position("PETR4", Decimal("1"), brl("10.00"))}
    state = PortfolioState(positions=positions, realized=())

    positions.clear()

    assert "PETR4" in state.positions
    assert isinstance(hash(state), int)


@pytest.mark.parametrize("quantity", ["0", "-1"])
def test_position_requires_positive_quantity(quantity: str) -> None:
    with pytest.raises(InvalidTransactionError):
        Position("PETR4", Decimal(quantity), brl("10.00"))


def test_positions_at_take_a_picture_at_the_end_of_each_date() -> None:
    entries = [
        Trade(
            trade_date=date(2026, 1, 10),
            ticker="ITSA4",
            side=TradeSide.BUY,
            quantity=Decimal(100),
            unit_price=Money(Decimal(10), Currency.BRL),
            fees=Money(Decimal(0), Currency.BRL),
        ),
        Trade(
            trade_date=date(2026, 2, 10),
            ticker="ITSA4",
            side=TradeSide.SELL,
            quantity=Decimal(40),
            unit_price=Money(Decimal(12), Currency.BRL),
            fees=Money(Decimal(0), Currency.BRL),
        ),
    ]

    pictures = positions_at(entries, [date(2026, 1, 9), date(2026, 1, 10), date(2026, 2, 28)])

    assert [{t: p.quantity for t, p in picture.items()} for picture in pictures] == [
        {},
        {"ITSA4": Decimal(100)},
        {"ITSA4": Decimal(60)},
    ]
