"""Quando um alerta de preço chegou (ADR 0062)."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import PriceAlertRow
from carteira.application.price_alerts import closes_since, see_alerts
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

TODAY = date(2026, 12, 30)
CREATED = datetime(2026, 12, 20, 15, tzinfo=UTC)
KEY = ("PETR4", Currency.BRL)


def alert(direction: str, price: str, ticker: str = "PETR4") -> PriceAlertRow:
    return PriceAlertRow(
        ticker=ticker,
        currency="BRL",
        direction=direction,
        price=Decimal(price),
        created_at=CREATED,
    )


def quote(price: str) -> dict[str, Quote]:
    now = datetime(2026, 12, 30, 15, tzinfo=UTC)
    return {"PETR4": Quote("PETR4", Money(Decimal(price), Currency.BRL), now, None)}


def test_a_touch_that_went_back_still_counts_but_not_before_the_alert() -> None:
    closes = {
        KEY: {
            date(2026, 12, 18): Decimal(25),
            date(2026, 12, 22): Decimal(28),
            date(2026, 12, 23): Decimal(32),
        }
    }
    [down] = see_alerts([alert("down", "28")], quote("31"), closes, TODAY)
    assert (down.reached_on, down.price_now) == (date(2026, 12, 22), Decimal(31))
    [low] = see_alerts([alert("down", "26")], quote("31"), closes, TODAY)
    assert low.reached_on is None


def test_the_price_now_counts_and_the_arrived_come_first() -> None:
    waiting, arrived = alert("up", "40", "ABEV3"), alert("up", "31")
    found = see_alerts([waiting, arrived], quote("31"), {}, TODAY)
    assert [(v.row.ticker, v.reached_on) for v in found] == [("PETR4", TODAY), ("ABEV3", None)]


def test_the_days_read_go_back_at_most_a_year() -> None:
    assert closes_since([], TODAY) == []
    days = closes_since([alert("up", "1")], TODAY)
    assert (days[0], days[-1]) == (date(2026, 12, 20), TODAY - timedelta(days=1))
    old = alert("up", "1")
    old.created_at = CREATED - timedelta(days=900)
    assert len(closes_since([old], TODAY)) == 365
