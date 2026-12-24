"""Em que corretoras cada ativo está, pelas negociações."""

from datetime import date
from decimal import Decimal

from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.brokers import brokers_by_ticker


def trade(side: TradeSide, quantity: int, broker: str | None, ticker: str = "ITSA4") -> Trade:
    return Trade(
        trade_date=date(2026, 1, 10),
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(10), Currency.BRL),
        fees=Money(Decimal(0), Currency.BRL),
        institution=broker,
    )


BUY, SELL = TradeSide.BUY, TradeSide.SELL


def test_lists_only_the_brokers_with_a_balance() -> None:
    entries = [trade(BUY, 10, "XP"), trade(BUY, 5, "Inter"), trade(SELL, 10, "XP")]

    assert brokers_by_ticker(entries) == {"ITSA4": ("Inter",)}


def test_several_brokers_come_in_alphabetical_order() -> None:
    entries = [trade(BUY, 10, "XP"), trade(BUY, 5, "Inter")]

    assert brokers_by_ticker(entries) == {"ITSA4": ("Inter", "XP")}


def test_sold_through_another_broker_falls_back_to_where_it_was_bought() -> None:
    entries = [trade(BUY, 10, "XP"), trade(SELL, 10, "XP"), trade(SELL, 2, "Inter")]

    assert brokers_by_ticker(entries) == {"ITSA4": ("XP",)}


def test_trades_without_a_broker_are_left_out() -> None:
    entries = [trade(BUY, 10, None), trade(BUY, 1, "XP", "BBAS3")]

    assert brokers_by_ticker(entries) == {"BBAS3": ("XP",)}
