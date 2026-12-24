from dataclasses import replace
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
    quantities_at,
    replay,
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


def test_day_trade_stays_out_of_the_position_and_average_cost() -> None:
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            buy(D2, "PETR4", "100", "20.00", "1.00"),
            sell(D2, "PETR4", "100", "21.00", "1.00"),
        ]
    )

    position = state.positions["PETR4"]
    assert position.quantity == Decimal("100")
    assert position.total_cost == brl("1000.00")
    (sale,) = state.realized
    assert sale.day_trade
    assert sale.quantity == Decimal("100")
    assert sale.proceeds == brl("2099.00")
    assert sale.cost_basis == brl("2001.00")
    assert sale.gross == brl("2100.00")
    assert sale.profit == brl("98.00")


def test_day_trade_extra_buy_enters_the_position_at_the_day_average() -> None:
    # Compra 300 (100 a 10 e 200 a 13: média 12) e vende 100 a 15: 100 casadas, 200 ficam.
    state = build_portfolio(
        [
            sell(D2, "PETR4", "100", "15.00"),
            buy(D2, "PETR4", "100", "10.00"),
            buy(D2, "PETR4", "200", "13.00"),
        ]
    )

    position = state.positions["PETR4"]
    assert position.quantity == Decimal("200")
    assert position.total_cost == brl("2400.00")
    (sale,) = state.realized
    assert sale.day_trade
    assert sale.profit == brl("300.00")


def test_day_trade_extra_sale_leaves_the_position_at_the_average_cost() -> None:
    # Tinha 100 a 10; no dia compra 50 a 20 e vende 150 a 22: 50 casadas, 100 da posição.
    state = build_portfolio(
        [
            buy(D1, "PETR4", "100", "10.00"),
            buy(D2, "PETR4", "50", "20.00"),
            sell(D2, "PETR4", "150", "22.00"),
        ]
    )

    assert state.positions == {}
    by_kind = {sale.day_trade: sale for sale in state.realized}
    assert by_kind[True].quantity == Decimal("50")
    assert by_kind[True].profit == brl("100.00")
    assert by_kind[False].quantity == Decimal("100")
    assert by_kind[False].cost_basis == brl("1000.00")
    assert by_kind[False].profit == brl("1200.00")
    assert by_kind[False].gross == brl("2200.00")


def test_day_trade_result_does_not_depend_on_the_import_order() -> None:
    entries = [
        buy(D1, "PETR4", "100", "10.00"),
        buy(D2, "PETR4", "30", "11.00", "0.50"),
        sell(D2, "PETR4", "50", "12.00", "0.70"),
        buy(D2, "PETR4", "40", "11.50"),
        sell(D2, "PETR4", "60", "12.50", "0.30"),
    ]

    forward = build_portfolio(entries)
    backward = build_portfolio(list(reversed(entries)))

    assert forward.positions == backward.positions

    def totals(state: PortfolioState) -> dict[bool, Decimal]:
        out: dict[bool, Decimal] = {}
        for sale in state.realized:
            out[sale.day_trade] = out.get(sale.day_trade, Decimal(0)) + sale.profit.amount
        # Só o último dos 34 dígitos pode mudar com a ordem: compara em centavos.
        return {kind: total.quantize(Decimal("0.01")) for kind, total in out.items()}

    assert totals(forward) == totals(backward)


def test_day_trade_sale_larger_than_the_day_and_the_position_is_rejected() -> None:
    with pytest.raises(InsufficientPositionError):
        build_portfolio([buy(D2, "PETR4", "10", "10.00"), sell(D2, "PETR4", "15", "11.00")])


def usd(side: TradeSide, day: date, quantity: str, price: str, fees: str = "0") -> Trade:
    return Trade(
        day,
        "AAPL",
        side,
        Decimal(quantity),
        Money(Decimal(price), Currency.USD),
        Money(Decimal(fees), Currency.USD),
    )


@pytest.mark.fiscal
def test_same_day_abroad_sells_what_was_held_before_first() -> None:
    """Caso exterior-003: a venda sai do que já havia, pelo preço médio de antes; a compra do
    dia entra inteira na posição."""
    entries = [
        usd(TradeSide.BUY, D1, "2", "100", "1"),
        usd(TradeSide.BUY, D2, "1", "150"),
        usd(TradeSide.SELL, D2, "1", "160", "1"),
    ]

    state = build_portfolio(entries)

    [sale] = state.realized
    assert (sale.cost_basis.amount, sale.profit.amount) == (Decimal("100.5"), Decimal("58.5"))
    assert not sale.day_trade
    assert sale.shortfall == 0
    position = state.positions["AAPL"]
    assert (position.quantity, position.total_cost.amount) == (Decimal(2), Decimal("250.5"))
    assert build_portfolio(list(reversed(entries))) == state  # a ordem do arquivo não muda nada


@pytest.mark.fiscal
def test_same_day_abroad_sells_the_day_purchases_at_their_average() -> None:
    """Sem nada antes: vende as compras do dia pelo custo médio delas, e a sobra fica."""
    entries = [
        usd(TradeSide.BUY, D2, "3", "100", "1"),
        usd(TradeSide.BUY, D2, "1", "120", "1"),
        usd(TradeSide.SELL, D2, "1", "130"),
        usd(TradeSide.SELL, D2, "1", "110"),
    ]

    state = build_portfolio(entries)

    # (300 + 1 + 120 + 1) / 4 = 105,50 por ação.
    assert [sale.cost_basis.amount for sale in state.realized] == [Decimal("105.5")] * 2
    assert sum(sale.profit.amount for sale in state.realized) == Decimal(29)
    position = state.positions["AAPL"]
    assert (position.quantity, position.total_cost.amount) == (Decimal(2), Decimal(211))


@pytest.mark.fiscal
def test_same_day_abroad_takes_the_rest_from_the_day_purchases() -> None:
    state = build_portfolio(
        [
            usd(TradeSide.BUY, D1, "1", "100"),
            usd(TradeSide.BUY, D2, "4", "150"),
            usd(TradeSide.SELL, D2, "3", "160"),
        ]
    )

    [sale] = state.realized
    assert sale.cost_basis.amount == Decimal(400)  # 100 da antiga + 2 das do dia
    position = state.positions["AAPL"]
    assert (position.quantity, position.total_cost.amount) == (Decimal(2), Decimal(300))


@pytest.mark.fiscal
def test_a_foreign_ledger_in_reais_follows_the_same_rule() -> None:
    """O imposto do exterior refaz o ledger convertido em reais: tem de casar passo a passo
    com o de dólar, e nunca virar day trade da B3."""
    in_reais = [
        buy(D1, "AAPL", "1", "500"),
        buy(D2, "AAPL", "4", "750"),
        sell(D2, "AAPL", "3", "800"),
    ]

    steps = [step for step in replay(in_reais, abroad=True) if step.sales]

    [sale] = [sale for step in steps for sale in step.sales]
    assert (sale.day_trade, sale.cost_basis.amount) == (False, Decimal(2000))
    [after] = positions_at(in_reais, [D2], abroad=True)
    assert after["AAPL"].total_cost.amount == Decimal(1500)
    assert [s.day_trade for step in replay(in_reais) for s in step.sales] == [True]


def test_same_day_abroad_sale_larger_than_everything_is_rejected() -> None:
    entries = [
        usd(TradeSide.BUY, D1, "1", "100"),
        usd(TradeSide.BUY, D2, "1", "100"),
        usd(TradeSide.SELL, D2, "3", "100"),
    ]

    with pytest.raises(InsufficientPositionError) as caught:
        build_portfolio(entries)

    assert (caught.value.requested, caught.value.held) == (Decimal(3), Decimal(2))

    accepted = [*entries[:2], replace(entries[2], accepts_shortfall=True)]
    state = build_portfolio(accepted)
    [sale] = state.realized
    assert (sale.shortfall, sale.cost_basis.amount) == (Decimal(1), Decimal(200))
    assert sale.cost_pending
    assert "AAPL" not in state.positions


def test_an_accepted_sale_larger_than_the_position_closes_it_and_says_what_is_missing() -> None:
    oversold = replace(sell(D3, "PETR4", "15", "20.00", "1.00"), accepts_shortfall=True)
    entries = [buy(D1, "PETR4", "10", "10.00"), oversold]

    state = build_portfolio(entries)

    [sale] = state.realized
    assert sale.quantity == Decimal(15)
    assert sale.shortfall == Decimal(5)
    assert sale.cost_pending  # o custo é só o das 10 que havia
    assert sale.cost_basis == brl("100.00")
    assert sale.proceeds == brl("299.00")
    assert state.positions == {}

    # Lançada a compra que faltava, a conta se acerta sozinha.
    fixed = build_portfolio([*entries, buy(D2, "PETR4", "5", "12.00")])
    [sale] = fixed.realized
    assert (sale.shortfall, sale.cost_pending) == (Decimal(0), False)
    assert sale.cost_basis == brl("160.00")


def test_an_accepted_sale_without_any_position_has_no_cost() -> None:
    state = build_portfolio([replace(sell(D1, "PETR4", "2", "20.00"), accepts_shortfall=True)])

    [sale] = state.realized
    assert (sale.shortfall, sale.cost_basis) == (Decimal(2), brl("0"))
    assert sale.cost_pending


def test_an_accepted_sale_in_a_day_trade_only_misses_the_leftover() -> None:
    state = build_portfolio(
        [
            buy(D2, "PETR4", "10", "10.00"),
            replace(sell(D2, "PETR4", "15", "11.00"), accepts_shortfall=True),
        ]
    )

    assert [(s.day_trade, s.quantity, s.shortfall) for s in state.realized] == [
        (True, Decimal(10), Decimal(0)),
        (False, Decimal(5), Decimal(5)),
    ]


def test_accepting_does_not_forgive_another_sale() -> None:
    accepted = replace(sell(D2, "PETR4", "15", "20.00"), accepts_shortfall=True)

    with pytest.raises(InsufficientPositionError):
        build_portfolio([buy(D1, "PETR4", "10", "10.00"), accepted, sell(D3, "PETR4", "1", "20")])


def test_day_trade_in_mixed_currencies_is_rejected() -> None:
    usd_sell = Trade(
        trade_date=D2,
        ticker="PETR4",
        side=TradeSide.SELL,
        quantity=Decimal("10"),
        unit_price=Money(Decimal("2"), Currency.USD),
        fees=Money(Decimal("0"), Currency.USD),
    )

    with pytest.raises(UnsupportedOperationError, match="moedas diferentes: confira a moeda"):
        build_portfolio([buy(D2, "PETR4", "10", "10.00"), usd_sell])


def test_replay_splits_a_day_trade_sale_in_two_parts() -> None:
    steps = list(
        replay(
            [
                buy(D1, "PETR4", "100", "10.00"),
                buy(D2, "PETR4", "50", "20.00"),
                sell(D2, "PETR4", "150", "22.00"),
            ]
        )
    )

    last = steps[-1]
    assert last.day_trade is not None
    assert last.day_trade.quantity == Decimal("50")
    assert last.sale is not None
    assert last.sale.quantity == Decimal("100")
    assert [part.day_trade for part in last.sales] == [True, False]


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


def test_quantities_at_answers_only_the_asked_pairs() -> None:
    def trade(day: date, ticker: str, side: TradeSide, quantity: int) -> Trade:
        zero = Money(Decimal(0), Currency.BRL)
        price = Money(Decimal(10), Currency.BRL)
        return Trade(day, ticker, side, Decimal(quantity), price, zero)

    entries = [
        trade(date(2026, 1, 10), "ITSA4", TradeSide.BUY, 100),
        trade(date(2026, 1, 10), "PETR4", TradeSide.BUY, 7),
        trade(date(2026, 2, 10), "ITSA4", TradeSide.SELL, 100),
    ]

    held = quantities_at(
        entries,
        [
            ("ITSA4", date(2026, 2, 10)),  # vendeu tudo no dia: sem posição
            ("ITSA4", date(2026, 1, 10)),
            ("ITSA4", date(2026, 1, 9)),
            ("VALE3", date(2026, 2, 10)),
        ],
    )

    assert held == {("ITSA4", date(2026, 1, 10)): Decimal(100)}
