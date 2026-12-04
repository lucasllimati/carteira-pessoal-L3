"""Nota de corretagem: rateio das taxas e casamento com os lançamentos já importados."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.brokerage import (
    Known,
    MatchStatus,
    NoteTrade,
    apportion,
    match_trades,
)
from carteira.domain.ledger import TradeSide

PREGAO = date(2026, 3, 10)
LIQUIDA = date(2026, 3, 12)


def trade(
    quantity: str, price: str, *, side: TradeSide = TradeSide.BUY, ticker: str | None = None
) -> NoteTrade:
    value = Decimal(quantity) * Decimal(price)
    return NoteTrade(side, ticker, ticker or "EMPRESA ON", Decimal(quantity), Decimal(price), value)


def known(
    key: str,
    quantity: str,
    price: str,
    *,
    day: date = LIQUIDA,
    side: TradeSide = TradeSide.BUY,
    ticker: str = "ITSA4",
) -> Known:
    return Known(key, day, ticker, side, Decimal(quantity), Decimal(price))


@pytest.mark.fiscal
def test_costs_are_split_by_value_and_add_up_to_the_cent() -> None:
    """Perguntão IRPF 2026, pergunta 708; IN RFB 1.585/2015, art. 56 (caso custos-001)."""
    trades = [trade("100", "10.00"), trade("100", "10.00"), trade("100", "10.00")]

    shares = apportion(trades, Decimal("1.00"))

    assert shares == [Decimal("0.34"), Decimal("0.33"), Decimal("0.33")]


@pytest.mark.fiscal
def test_a_bigger_trade_takes_a_bigger_share() -> None:
    """Perguntão IRPF 2026, pergunta 708 (caso custos-001)."""
    shares = apportion([trade("300", "10.00"), trade("100", "10.00")], Decimal("4.00"))

    assert shares == [Decimal("3.00"), Decimal("1.00")]


@pytest.mark.fiscal
def test_buys_and_sales_share_by_their_gross_value() -> None:
    """Perguntão IRPF 2026, pergunta 708 (caso custos-001)."""
    trades = [trade("100", "10.00"), trade("300", "10.00", side=TradeSide.SELL)]

    assert apportion(trades, Decimal("4.00")) == [Decimal("1.00"), Decimal("3.00")]


def test_no_cost_gives_zero_to_each() -> None:
    assert apportion([trade("1", "5.00")], Decimal(0)) == [Decimal("0.00")]


def test_matches_by_settlement_date_quantity_and_price_without_a_ticker() -> None:
    [found] = match_trades([trade("100", "10.00")], [known("a", "100", "10.00")], PREGAO, LIQUIDA)

    assert (found.status, found.keys) == (MatchStatus.MATCHED, ("a",))


def test_matches_by_the_trade_date_too() -> None:
    [found] = match_trades(
        [trade("100", "10.00")], [known("a", "100", "10.00", day=PREGAO)], PREGAO, LIQUIDA
    )

    assert found.status is MatchStatus.MATCHED


@pytest.mark.parametrize(
    "other",
    [
        known("a", "101", "10.00"),
        known("a", "100", "10.02"),
        known("a", "100", "10.00", side=TradeSide.SELL),
        known("a", "100", "10.00", day=date(2026, 3, 11)),
    ],
)
def test_a_different_trade_is_not_matched(other: Known) -> None:
    [found] = match_trades([trade("100", "10.00")], [other], PREGAO, LIQUIDA)

    assert (found.status, found.keys) == (MatchStatus.MISSING, ())


def test_two_candidates_are_left_for_the_person_to_choose() -> None:
    options = [known("a", "100", "10.00"), known("b", "100", "10.00", ticker="PETR4")]

    [found] = match_trades([trade("100", "10.00")], options, PREGAO, LIQUIDA)

    assert (found.status, found.keys) == (MatchStatus.AMBIGUOUS, ("a", "b"))


def test_the_ticker_of_the_note_decides_between_candidates() -> None:
    options = [known("a", "10", "50.00", ticker="HGLG11"), known("b", "10", "50.00")]

    [found] = match_trades([trade("10", "50.00", ticker="HGLG11")], options, PREGAO, LIQUIDA)

    assert found.keys == ("a",)


def test_two_equal_lines_take_the_two_equal_trades() -> None:
    lines = [trade("10", "50.00", ticker="HGLG11"), trade("10", "50.00", ticker="HGLG11")]
    options = [
        known("a", "10", "50.00", ticker="HGLG11"),
        known("b", "10", "50.00", ticker="HGLG11"),
    ]

    found = match_trades(lines, options, PREGAO, LIQUIDA)

    assert sorted(m.keys[0] for m in found) == ["a", "b"]


def test_lines_that_b3_added_together_match_one_trade() -> None:
    lines = [trade("30", "10.00"), trade("70", "10.00")]

    found = match_trades(lines, [known("a", "100", "10.00")], PREGAO, LIQUIDA)

    assert [(m.status, m.keys) for m in found] == [(MatchStatus.MATCHED, ("a",))] * 2
