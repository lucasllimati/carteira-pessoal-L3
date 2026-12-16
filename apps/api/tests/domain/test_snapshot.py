"""Como a carteira mudou: a foto numa data passada ao lado da de hoje."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.snapshot import compare_dates

BRL, USD = Currency.BRL, Currency.USD
DAY, TODAY = date(2025, 12, 31), date(2026, 4, 2)


def trade(day: date, ticker: str, side: TradeSide, quantity: str, price: str) -> Trade:
    currency = USD if ticker == "VOO" else BRL
    return Trade(
        trade_date=day,
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        unit_price=Money(Decimal(price), currency),
        fees=Money.zero(currency),
    )


ENTRIES = [
    trade(date(2025, 3, 10), "ITSA4", TradeSide.BUY, "100", "10"),
    trade(date(2025, 4, 10), "MXRF11", TradeSide.BUY, "100", "10"),
    trade(date(2025, 5, 12), "VOO", TradeSide.BUY, "1", "500"),
    trade(date(2025, 6, 10), "PETR4", TradeSide.BUY, "10", "30"),
    trade(date(2025, 7, 10), "PETR4", TradeSide.SELL, "10", "35"),
    trade(date(2026, 2, 10), "ITSA4", TradeSide.BUY, "50", "12"),
    trade(date(2026, 3, 10), "MXRF11", TradeSide.SELL, "100", "10"),
    trade(date(2026, 3, 12), "BBAS3", TradeSide.BUY, "20", "25"),
]
CLOSES = {
    "ITSA4": {date(2025, 12, 30): Decimal(11), date(2026, 4, 1): Decimal(13)},
    "MXRF11": {date(2025, 12, 30): Decimal(9)},
}


def rows(**more: object) -> dict[str, tuple[str, str, str, str, bool, bool]]:
    found = compare_dates(ENTRIES, CLOSES, day=DAY, today=TODAY, currency=BRL, **more)  # type: ignore[arg-type]
    return {
        r.ticker: (
            str(r.then.quantity),
            str(r.then.value.amount),
            str(r.now.quantity),
            str(r.now.value.amount),
            r.then.at_cost,
            r.now.at_cost,
        )
        for r in found
    }


def test_each_asset_on_both_days() -> None:
    """Fechamento de 30/12 (último até 31/12) antes e o de ontem hoje; sem preço, o custo."""
    assert rows() == {
        "BBAS3": ("0", "0", "20", "500", False, True),  # entrou, sem fechamento conhecido
        "ITSA4": ("100", "1100", "150", "1950", False, False),
        "MXRF11": ("100", "900", "0", "0", False, False),  # saiu
    }


def test_an_asset_bought_and_sold_before_the_day_stays_out() -> None:
    assert "PETR4" not in rows()


def test_the_quote_of_now_only_changes_today() -> None:
    found = rows(live={"ITSA4": Money(Decimal(20), BRL)})

    assert found["ITSA4"] == ("100", "1100", "150", "3000", False, False)


def test_a_split_shows_the_quantity_of_each_day() -> None:
    entries = [
        ENTRIES[0],
        CorporateEvent(
            event_date=date(2026, 3, 2),
            ticker="ITSA4",
            kind=CorporateEventKind.SPLIT,
            quantity=Decimal(100),
            currency=BRL,
        ),
    ]
    closes = {"ITSA4": {date(2025, 12, 30): Decimal(10), date(2026, 4, 1): Decimal(5)}}

    (row,) = compare_dates(entries, closes, day=DAY, today=TODAY, currency=BRL)

    assert (row.then.quantity, row.now.quantity) == (Decimal(100), Decimal(200))
    assert row.then.value == row.now.value == Money(Decimal(1000), BRL)


def test_the_day_has_to_be_before_today() -> None:
    with pytest.raises(ValueError, match="anterior a hoje"):
        compare_dates(ENTRIES, CLOSES, day=TODAY, today=TODAY, currency=BRL)
