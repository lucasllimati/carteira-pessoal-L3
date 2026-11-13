"""Invariantes do motor de posição, verificadas com dados gerados (hypothesis)."""

from datetime import date, timedelta
from decimal import Decimal

from hypothesis import assume, given
from hypothesis import strategies as st

from carteira.domain.ledger import Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio

START = date(2026, 1, 5)
TOLERANCE = Decimal("1e-12")

quantities = st.decimals(min_value=Decimal("0.0001"), max_value=Decimal(100_000), places=4)
prices = st.decimals(min_value=Decimal("0.01"), max_value=Decimal(10_000), places=2)
fees = st.decimals(min_value=Decimal(0), max_value=Decimal(50), places=2)
lots = st.lists(st.tuples(quantities, prices, fees), min_size=1, max_size=8)
fractions = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("0.99"), places=2)
ratios = st.decimals(min_value=Decimal("0.01"), max_value=Decimal(100), places=2)


def brl(amount: Decimal) -> Money:
    return Money(amount, Currency.BRL)


def buys(lot_list: list[tuple[Decimal, Decimal, Decimal]]) -> list[Trade]:
    return [
        Trade(
            trade_date=START + timedelta(days=i),
            ticker="ITSA4",
            side=TradeSide.BUY,
            quantity=quantity,
            unit_price=brl(price),
            fees=brl(fee),
        )
        for i, (quantity, price, fee) in enumerate(lot_list)
    ]


def sale(day: date, quantity: Decimal, price: Decimal) -> Trade:
    return Trade(
        trade_date=day,
        ticker="ITSA4",
        side=TradeSide.SELL,
        quantity=quantity,
        unit_price=brl(price),
        fees=brl(Decimal(0)),
    )


def total_bought_cost(trades: list[Trade]) -> Decimal:
    return sum((t.gross_value.amount + t.fees.amount for t in trades), Decimal(0))


def total_quantity(trades: list[Trade]) -> Decimal:
    return sum((t.quantity for t in trades), Decimal(0))


@given(lots, prices)
def test_selling_everything_closes_position_and_consumes_all_cost(
    lot_list: list[tuple[Decimal, Decimal, Decimal]], price: Decimal
) -> None:
    purchases = buys(lot_list)
    last_day = START + timedelta(days=len(purchases))

    state = build_portfolio([*purchases, sale(last_day, total_quantity(purchases), price)])

    assert "ITSA4" not in state.positions
    assert state.realized[0].cost_basis.amount == total_bought_cost(purchases)


@given(lots, fractions, prices)
def test_partial_sale_preserves_average_cost(
    lot_list: list[tuple[Decimal, Decimal, Decimal]], fraction: Decimal, price: Decimal
) -> None:
    purchases = buys(lot_list)
    held = total_quantity(purchases)
    sold = (held * fraction).quantize(Decimal("0.0001"))
    assume(Decimal(0) < sold < held)
    before = build_portfolio(purchases).positions["ITSA4"].average_cost.amount

    after_state = build_portfolio(
        [*purchases, sale(START + timedelta(days=len(purchases)), sold, price)]
    )

    after = after_state.positions["ITSA4"].average_cost.amount
    assert abs(after - before) <= TOLERANCE * max(before, Decimal(1))


@given(lots, fractions, prices)
def test_cost_is_conserved_between_position_and_sales(
    lot_list: list[tuple[Decimal, Decimal, Decimal]], fraction: Decimal, price: Decimal
) -> None:
    purchases = buys(lot_list)
    held = total_quantity(purchases)
    sold = (held * fraction).quantize(Decimal("0.0001"))
    assume(Decimal(0) < sold < held)

    state = build_portfolio([*purchases, sale(START + timedelta(days=len(purchases)), sold, price)])

    remaining = state.positions["ITSA4"].total_cost.amount
    consumed = state.realized[0].cost_basis.amount
    bought = total_bought_cost(purchases)
    assert abs(remaining + consumed - bought) <= TOLERANCE * max(bought, Decimal(1))


@given(lots, ratios)
def test_split_scales_quantity_and_preserves_total_cost(
    lot_list: list[tuple[Decimal, Decimal, Decimal]], ratio: Decimal
) -> None:
    purchases = buys(lot_list)
    split = Split(ex_date=START + timedelta(days=len(purchases)), ticker="ITSA4", ratio=ratio)

    position = build_portfolio([*purchases, split]).positions["ITSA4"]

    assert position.quantity == total_quantity(purchases) * ratio
    assert position.total_cost.amount == total_bought_cost(purchases)


@given(lots)
def test_purchase_order_does_not_change_the_position(
    lot_list: list[tuple[Decimal, Decimal, Decimal]],
) -> None:
    same_day = [
        Trade(
            trade_date=START,
            ticker="ITSA4",
            side=TradeSide.BUY,
            quantity=quantity,
            unit_price=brl(price),
            fees=brl(fee),
        )
        for quantity, price, fee in lot_list
    ]

    forward = build_portfolio(same_day).positions["ITSA4"]
    backward = build_portfolio(list(reversed(same_day))).positions["ITSA4"]

    assert forward.quantity == backward.quantity
    assert forward.total_cost == backward.total_cost
