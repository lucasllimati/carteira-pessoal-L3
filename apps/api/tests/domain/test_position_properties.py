"""Invariantes do motor de posição, verificadas com dados gerados (hypothesis).

Cada cenário: compras em dias distintos, depois uma sequência de vendas parciais e
desdobramentos/grupamentos (inclusive fatores inexatos como 3:1), e no fim a venda
do saldo. Um modelo simples, calculado no próprio teste, acompanha a quantidade.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext

from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.ledger import LedgerEntry, Split, Trade, TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.position import build_portfolio

START = date(2026, 1, 5)
TICKER = "ITSA4"
RELATIVE_TOLERANCE = Decimal("1e-20")

quantities = st.decimals(min_value=Decimal("0.0001"), max_value=Decimal(100_000), places=4)
prices = st.decimals(min_value=Decimal("0.01"), max_value=Decimal(10_000), places=2)
fees = st.decimals(min_value=Decimal(0), max_value=Decimal(50), places=2)
lots = st.lists(st.tuples(quantities, prices, fees), min_size=1, max_size=6)
fractions = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("0.99"), places=2)
split_factors = st.tuples(st.integers(1, 30), st.integers(1, 30)).filter(lambda f: f[0] != f[1])
actions = st.lists(
    st.one_of(st.tuples(st.just("sell"), fractions), st.tuples(st.just("split"), split_factors)),
    max_size=8,
)


def brl(amount: Decimal) -> Money:
    return Money(amount, Currency.BRL)


def trade(day: date, side: TradeSide, quantity: Decimal, price: Decimal, fee: Decimal) -> Trade:
    return Trade(
        trade_date=day,
        ticker=TICKER,
        side=side,
        quantity=quantity,
        unit_price=brl(price),
        fees=brl(fee),
    )


@dataclass
class Scenario:
    entries: list[LedgerEntry]
    bought_cost: Decimal
    expected_quantity: Decimal
    cost_factor: Decimal  # produto de from/to dos eventos: escala o preço médio
    final_sale: Trade


def build_scenario(
    lot_list: list[tuple[Decimal, Decimal, Decimal]],
    action_list: list[tuple[str, object]],
    sale_price: Decimal,
) -> Scenario:
    entries: list[LedgerEntry] = []
    day = START
    held = Decimal(0)
    bought = Decimal(0)
    factor = Decimal(1)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for quantity, price, fee in lot_list:
            entries.append(trade(day, TradeSide.BUY, quantity, price, fee))
            held += quantity
            bought += price * quantity + fee
            day += timedelta(days=1)
        for kind, value in action_list:
            if kind == "split":
                from_quantity, to_quantity = value  # type: ignore[misc]
                entries.append(Split(day, TICKER, from_quantity, to_quantity))
                held = held * to_quantity / from_quantity
                factor = factor * from_quantity / to_quantity
            else:
                sold = (held * value).quantize(Decimal("0.0001"), rounding=ROUND_DOWN)  # type: ignore[operator]
                if not Decimal(0) < sold < held:
                    continue
                entries.append(trade(day, TradeSide.SELL, sold, sale_price, Decimal(0)))
                held -= sold
            day += timedelta(days=1)
    final_sale = trade(day, TradeSide.SELL, held, sale_price, Decimal(0))
    return Scenario(entries, bought, held, factor, final_sale)


def close_to(actual: Decimal, expected: Decimal) -> bool:
    return abs(actual - expected) <= RELATIVE_TOLERANCE * max(abs(expected), Decimal(1))


@given(lots, actions, prices)
def test_quantity_follows_buys_sales_and_splits(
    lot_list: list[tuple[Decimal, Decimal, Decimal]],
    action_list: list[tuple[str, object]],
    sale_price: Decimal,
) -> None:
    scenario = build_scenario(lot_list, action_list, sale_price)

    position = build_portfolio(scenario.entries).positions[TICKER]

    assert position.quantity == scenario.expected_quantity


@given(lots, actions, prices)
def test_average_cost_is_never_negative_and_only_splits_change_it(
    lot_list: list[tuple[Decimal, Decimal, Decimal]],
    action_list: list[tuple[str, object]],
    sale_price: Decimal,
) -> None:
    scenario = build_scenario(lot_list, action_list, sale_price)
    purchases = scenario.entries[: len(lot_list)]
    initial = build_portfolio(purchases).positions[TICKER].average_cost.amount

    position = build_portfolio(scenario.entries).positions[TICKER]

    assert position.average_cost.amount >= 0
    assert close_to(position.average_cost.amount, initial * scenario.cost_factor)


@given(lots, actions, prices)
def test_selling_the_balance_closes_and_consumes_exactly_the_bought_cost(
    lot_list: list[tuple[Decimal, Decimal, Decimal]],
    action_list: list[tuple[str, object]],
    sale_price: Decimal,
) -> None:
    scenario = build_scenario(lot_list, action_list, sale_price)

    state = build_portfolio([*scenario.entries, scenario.final_sale])

    assert TICKER not in state.positions
    consumed = sum((sale.cost_basis.amount for sale in state.realized), Decimal(0))
    assert close_to(consumed, scenario.bought_cost)


@given(lots)
def test_purchase_order_within_a_day_does_not_change_the_position(
    lot_list: list[tuple[Decimal, Decimal, Decimal]],
) -> None:
    same_day = [trade(START, TradeSide.BUY, q, p, f) for q, p, f in lot_list]

    forward = build_portfolio(same_day).positions[TICKER]
    backward = build_portfolio(list(reversed(same_day))).positions[TICKER]

    assert forward.quantity == backward.quantity
    assert forward.total_cost == backward.total_cost
