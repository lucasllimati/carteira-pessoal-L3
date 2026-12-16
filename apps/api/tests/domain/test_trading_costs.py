"""Custos de negociação por ano e moeda."""

from datetime import date
from decimal import Decimal

from carteira.domain.ledger import Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.trading_costs import YearCosts, trading_costs


def trade(day: date, side: TradeSide, fees: str, currency: Currency = Currency.BRL) -> Trade:
    return Trade(
        trade_date=day,
        ticker="ITSA4" if currency is Currency.BRL else "VOO",
        side=side,
        quantity=Decimal(10),
        unit_price=Money(Decimal(10), currency),
        fees=Money(Decimal(fees), currency),
    )


def test_buys_and_sales_add_up_per_year_and_currency_newest_first() -> None:
    entries = [
        trade(date(2025, 3, 10), TradeSide.BUY, "1.10"),
        trade(date(2025, 8, 11), TradeSide.SELL, "2.20"),
        trade(date(2026, 2, 10), TradeSide.BUY, "0.05"),
        trade(date(2026, 2, 10), TradeSide.BUY, "3.00", Currency.USD),
    ]

    assert trading_costs(entries) == [
        YearCosts(2026, Money(Decimal("0.05"), Currency.BRL)),
        YearCosts(2026, Money(Decimal("3.00"), Currency.USD)),
        YearCosts(2025, Money(Decimal("3.30"), Currency.BRL)),
    ]


def test_trades_without_costs_and_corporate_events_are_left_out() -> None:
    entries = [
        trade(date(2025, 3, 10), TradeSide.BUY, "0"),
        Split(ex_date=date(2025, 4, 10), ticker="ITSA4", from_quantity=1, to_quantity=2),
    ]

    assert trading_costs(entries) == []
