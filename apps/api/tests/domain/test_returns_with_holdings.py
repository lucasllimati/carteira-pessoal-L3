"""Rentabilidade da carteira inteira: a bolsa com a renda fixa e os outros investimentos."""

from datetime import date
from decimal import Decimal

from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, HoldingMark, value_marks
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.returns import Flows, time_weighted, with_holdings
from carteira.domain.portfolio.value_history import ValuePoint

BRL = Currency.BRL
D1, D2, D3, D4 = date(2026, 3, 2), date(2026, 3, 3), date(2026, 3, 4), date(2026, 3, 5)


def brl(value: str) -> Money:
    return Money(Decimal(value), BRL)


def point(day: date, market: str) -> ValuePoint:
    return ValuePoint(day, BRL, brl(market), brl(market), brl("0"), 0)


def entry(day: date, kind: HoldingEntryKind, amount: str = "0") -> HoldingEntry:
    return HoldingEntry(day, kind, brl(amount))


STOCKS = [point(D1, "1000"), point(D2, "1000"), point(D3, "1000"), point(D4, "1000")]
STOCK_FLOWS = {D1: Flows(Decimal(1000), Decimal(0))}


def indexes(points: list[ValuePoint], flows: dict[date, Flows]) -> list[str]:
    return [f"{p.index:.2f}" for p in time_weighted(points, flows)]


def test_marks_follow_deposits_and_informed_balances() -> None:
    marks = value_marks(
        [entry(D1, HoldingEntryKind.DEPOSIT, "1000"), entry(D3, HoldingEntryKind.BALANCE, "1010")],
        BRL,
    )

    assert marks == [
        HoldingMark(D1, Decimal(1000), Decimal(1000), Decimal(0)),
        HoldingMark(D3, Decimal(1010), Decimal(0), Decimal(0)),
    ]


def test_the_holding_value_and_its_deposits_join_the_series() -> None:
    marks = value_marks(
        [entry(D2, HoldingEntryKind.DEPOSIT, "1000"), entry(D4, HoldingEntryKind.BALANCE, "1100")],
        BRL,
    )

    points, flows = with_holdings(STOCKS, STOCK_FLOWS, [marks])

    assert [p.market_value.amount for p in points] == [1000, 2000, 2000, 2100]
    assert flows[D2] == Flows(Decimal(1000), Decimal(0))
    assert indexes(points, flows) == ["100.00", "100.00", "100.00", "105.00"]


def test_a_starting_balance_is_money_in_not_a_gain() -> None:
    marks = value_marks([entry(D2, HoldingEntryKind.BALANCE, "500")], BRL)

    points, flows = with_holdings(STOCKS, STOCK_FLOWS, [marks])

    assert indexes(points, flows) == ["100.00", "100.00", "100.00", "100.00"]


def test_closing_takes_the_value_out_without_a_loss() -> None:
    marks = value_marks(
        [entry(D1, HoldingEntryKind.DEPOSIT, "1000"), entry(D3, HoldingEntryKind.CLOSE)], BRL
    )

    points, flows = with_holdings(STOCKS, STOCK_FLOWS, [marks])

    assert [p.market_value.amount for p in points] == [2000, 2000, 1000, 1000]
    assert indexes(points, flows) == ["100.00", "100.00", "100.00", "100.00"]


def test_a_withdrawal_with_unknown_capital_moves_nothing() -> None:
    marks = value_marks([entry(D2, HoldingEntryKind.WITHDRAWAL, "300")], BRL)

    points, flows = with_holdings(STOCKS, STOCK_FLOWS, [marks])

    assert flows == STOCK_FLOWS
    assert [p.market_value.amount for p in points] == [1000, 1000, 1000, 1000]


def test_a_withdrawal_above_the_value_shows_the_yield() -> None:
    marks = value_marks(
        [
            entry(D1, HoldingEntryKind.DEPOSIT, "1000"),
            entry(D3, HoldingEntryKind.WITHDRAWAL, "1100"),
        ],
        BRL,
    )

    points, flows = with_holdings(STOCKS, STOCK_FLOWS, [marks])

    assert flows[D3] == Flows(Decimal(0), Decimal(1100))
    assert indexes(points, flows) == ["100.00", "100.00", "105.00", "105.00"]
