"""Preços oficiais dos eventos (ADR 0048): só sugere quando não há dúvida."""

from datetime import date
from decimal import Decimal
from fractions import Fraction

from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.event_prices import (
    BonusPrice,
    CompanyBonuses,
    Filing,
    SubscriptionOffer,
    bonus_hint,
    open_offers,
    percentage_of,
    subscription_hint,
)

BRL = Currency.BRL
OFFER = SubscriptionOffer(
    "HGLG11", date(2026, 8, 20), Decimal("166.50"), Decimal("19.76415376209"), date(2026, 9, 3)
)
OLDER = SubscriptionOffer(
    "HGLG11", date(2026, 2, 10), Decimal("166.58"), Decimal("9.9"), date(2026, 3, 2)
)


def bought(quantity: str, day: date = date(2026, 1, 5)) -> Trade:
    price = Money(Decimal(100), BRL)
    return Trade(day, "HGLG11", TradeSide.BUY, Decimal(quantity), price, Money.zero(BRL))


def test_the_receipt_takes_the_price_of_the_only_offer_that_closed_before() -> None:
    hint = subscription_hint("HGLG11", date(2026, 10, 1), [OLDER, OFFER])
    assert hint is not None
    assert hint.price == Decimal("166.50")
    assert subscription_hint("HGLG11", date(2026, 9, 2), [OFFER]) is None  # antes do prazo
    assert subscription_hint("KNRI11", date(2026, 10, 1), [OFFER]) is None


def test_two_offers_in_the_window_suggest_nothing() -> None:
    near = SubscriptionOffer(
        "HGLG11", date(2026, 6, 1), Decimal(150), Decimal(5), date(2026, 6, 20)
    )
    assert subscription_hint("HGLG11", date(2026, 10, 1), [near, OFFER]) is None


def test_the_bonus_price_needs_the_same_percentage() -> None:
    found = CompanyBonuses((BonusPrice(date(2022, 3, 10), Decimal(10), Decimal("4.12816527")),))
    ex_date = date(2022, 4, 19)
    hint = bonus_hint(ex_date, found, percentage_of(Fraction("1.1")))
    assert hint is not None
    assert hint.price == Decimal("4.12816527")
    assert bonus_hint(ex_date, found, percentage_of(Fraction("1.2"))) is None
    assert bonus_hint(date(2023, 4, 19), found) is None
    assert bonus_hint(ex_date, None) is None


def test_different_prices_leave_only_the_first_filing() -> None:
    found = CompanyBonuses(
        (
            BonusPrice(date(2024, 4, 1), Decimal(10), Decimal(4)),
            BonusPrice(date(2024, 4, 2), Decimal(10), Decimal(5)),
        ),
        (Filing(date(2024, 4, 16), "a", "url-1"), Filing(date(2024, 4, 18), "b", "url-2")),
    )
    hint = bonus_hint(date(2024, 4, 18), found)
    assert hint is not None
    assert (hint.price, hint.url) == (None, "url-1")


def test_open_offers_count_whole_rights_on_the_record_date() -> None:
    entries = {"HGLG11": [bought("52"), bought("100", date(2026, 8, 21))]}
    [found] = open_offers([OLDER, OFFER], entries, today=date(2026, 9, 1))
    assert (found.held, found.rights) == (Decimal(52), Decimal(10))  # 52 x 19,76% = 10,27
    assert found.total == Decimal("1665.00")
    assert open_offers([OFFER], entries, today=date(2026, 9, 4)) == []
    assert open_offers([OFFER], {"HGLG11": [bought("5")]}, today=date(2026, 9, 1)) == []


def test_before_the_record_date_the_position_is_the_one_of_today() -> None:
    [found] = open_offers([OFFER], {"HGLG11": [bought("52")]}, today=date(2026, 8, 15))
    assert found.held == Decimal(52)
