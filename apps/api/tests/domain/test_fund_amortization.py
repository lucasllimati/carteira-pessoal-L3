"""Amortização de fundo: o capital devolvido sai do custo (dúvida 35, caso fii-003)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.errors import InvalidTransactionError, NoPositionError
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.asset_history import StepKind, asset_history
from carteira.domain.portfolio.brokers import broker_split
from carteira.domain.portfolio.event_search import same_direction
from carteira.domain.portfolio.history import money_in, monthly_history
from carteira.domain.portfolio.position import apply_candidates, build_portfolio
from carteira.domain.portfolio.returns import cash_flows

BUY_DAY = date(2026, 3, 2)
WITH = date(2026, 3, 13)  # sexta-feira
MONDAY = date(2026, 3, 16)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def trade(day: date, side: TradeSide, quantity: str, price: str) -> Trade:
    return Trade(day, "HGLG11", side, Decimal(quantity), brl(price), brl("0"))


def amortization(quantity: str = "10", per_share: str = "8.50", day: date = WITH) -> CorporateEvent:
    return CorporateEvent(
        day,
        "HGLG11",
        CorporateEventKind.AMORTIZATION,
        Decimal(quantity),
        Currency.BRL,
        brl(per_share),
    )


BUY = trade(BUY_DAY, TradeSide.BUY, "10", "100")


@pytest.mark.fiscal
def test_the_capital_given_back_leaves_the_cost_and_keeps_the_quantity() -> None:
    position = build_portfolio([BUY, amortization()]).positions["HGLG11"]

    assert position.quantity == Decimal(10)
    assert position.total_cost == brl("915.00")
    assert position.average_cost == brl("91.5")


@pytest.mark.fiscal
def test_a_later_sale_uses_the_lower_cost() -> None:
    state = build_portfolio([BUY, amortization(), trade(MONDAY, TradeSide.SELL, "10", "95")])

    assert state.realized[0].profit == brl("35.00")


def test_trades_of_the_record_day_come_first() -> None:
    """Vale quem tinha a cota no fim da data com: a compra do dia conta, a venda não."""
    bought = build_portfolio([amortization("15"), BUY, trade(WITH, TradeSide.BUY, "5", "100")])
    assert bought.positions["HGLG11"].total_cost == brl("1372.50")

    with pytest.raises(InvalidTransactionError, match="mais cotas"):
        build_portfolio([BUY, trade(WITH, TradeSide.SELL, "5", "100"), amortization("10")])


def test_the_whole_cost_can_be_given_back_but_no_more() -> None:
    zero = build_portfolio([BUY, amortization(per_share="100")]).positions["HGLG11"]
    assert zero.total_cost == brl("0")

    with pytest.raises(InvalidTransactionError, match="passa do custo"):
        build_portfolio([BUY, amortization(per_share="100.01")])


def test_needs_a_position() -> None:
    with pytest.raises(NoPositionError):
        build_portfolio([amortization()])
    assert apply_candidates([], [amortization()]).accepted == ()


@pytest.mark.parametrize(
    ("currency", "value"),
    [(Currency.BRL, None), (Currency.BRL, "0"), (Currency.USD, "1")],
)
def test_needs_a_value_in_reais(currency: Currency, value: str | None) -> None:
    cost = None if value is None else Money(Decimal(value), currency)
    with pytest.raises(InvalidTransactionError):
        CorporateEvent(WITH, "HGLG11", CorporateEventKind.AMORTIZATION, Decimal(1), currency, cost)


def test_the_money_comes_back_as_a_flow_when_the_price_drops() -> None:
    """Sem o fluxo, a queda da cota pareceria perda na rentabilidade."""
    flows = cash_flows([BUY, amortization()], Currency.BRL, lambda _: True)

    assert flows[MONDAY].sales == Decimal("85.00")
    assert WITH not in flows
    midweek = amortization(day=date(2026, 3, 11))
    assert date(2026, 3, 12) in cash_flows([BUY, midweek], Currency.BRL, lambda _: True)


def test_history_counts_it_as_money_that_came_back() -> None:
    month = monthly_history([BUY, amortization()])[0]
    assert (month.bought, month.sold, month.invested) == (brl("1000"), brl("85"), brl("915"))
    assert [flow.amount for flow in money_in([BUY, amortization()])] == [brl("1000"), brl("-85")]


def test_asset_history_shows_the_total_and_the_new_average() -> None:
    row = asset_history([("t1", BUY), ("e1", amortization())], [], "HGLG11")[1]

    assert row.kind is StepKind.AMORTIZATION
    assert row.held == Decimal(10)
    assert (row.unit_price, row.amount, row.average) == (brl("8.50"), brl("85"), brl("91.5"))


def test_the_shares_of_each_broker_stay_the_same() -> None:
    assert broker_split([BUY, amortization()]) == broker_split([BUY])


def test_it_never_matches_a_public_split() -> None:
    for kind in (CorporateEventKind.SPLIT, CorporateEventKind.REVERSE_SPLIT):
        assert not same_direction(CorporateEventKind.AMORTIZATION, kind)
