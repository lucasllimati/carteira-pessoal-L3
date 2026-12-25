"""Em que corretoras cada ativo está, pelas negociações."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from time import perf_counter

import pytest

from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Split, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.brokers import broker_split, brokers_by_ticker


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


def on(day: date, side: TradeSide, quantity: int, broker: str | None) -> Trade:
    return replace(trade(side, quantity, broker), trade_date=day)


def test_split_by_broker_shows_what_has_no_broker() -> None:
    entries = [trade(BUY, 60, "XP"), trade(BUY, 30, "Inter"), trade(BUY, 10, None)]

    assert broker_split(entries) == {
        "ITSA4": (("XP", Decimal(60)), ("Inter", Decimal(30)), (None, Decimal(10)))
    }


def test_shares_bought_before_a_split_count_by_todays_quantity() -> None:
    split = Split(date(2026, 3, 1), "ITSA4", 1, 2)
    entries = [
        on(date(2026, 3, 1), BUY, 100, "Inter"),  # na data-ex, já desdobrada
        split,
        on(date(2026, 1, 1), BUY, 50, "XP"),
    ]

    assert broker_split(entries)["ITSA4"] == (("Inter", Decimal(50)), ("XP", Decimal(50)))


@pytest.mark.parametrize(
    ("kind", "quantity", "later"),
    [
        (CorporateEventKind.SPLIT, 100, 200),
        (CorporateEventKind.BONUS, 10, 110),
        (CorporateEventKind.REVERSE_SPLIT, 10, 10),
    ],
)
def test_events_scale_what_was_already_held(
    kind: CorporateEventKind, quantity: int, later: int
) -> None:
    event = CorporateEvent(date(2026, 2, 1), "ITSA4", kind, Decimal(quantity), Currency.BRL)
    entries = [
        on(date(2026, 1, 1), BUY, 100, "XP"),
        event,
        on(date(2026, 3, 1), BUY, later, "Inter"),
    ]

    assert broker_split(entries)["ITSA4"] == (("Inter", Decimal(50)), ("XP", Decimal(50)))


def test_a_sale_through_another_broker_is_shared_by_the_rest() -> None:
    entries = [trade(BUY, 75, "XP"), trade(BUY, 25, "Inter"), trade(SELL, 20, None)]

    assert broker_split(entries)["ITSA4"] == (("XP", Decimal(75)), ("Inter", Decimal(25)))
    assert broker_split([trade(BUY, 10, "XP"), trade(SELL, 10, "XP")]) == {}


def event(day: date, kind: CorporateEventKind, quantity: int) -> CorporateEvent:
    return CorporateEvent(day, "ITSA4", kind, Decimal(quantity), Currency.BRL)


def test_events_on_the_same_day_follow_the_order_of_the_position() -> None:
    day = date(2026, 2, 1)
    entries = [
        on(date(2026, 1, 1), BUY, 100, "XP"),
        event(day, CorporateEventKind.BONUS, 10),  # gravada antes do grupamento
        event(day, CorporateEventKind.REVERSE_SPLIT, 10),
        on(date(2026, 3, 1), BUY, 20, "Inter"),
    ]

    # 100 viram 10 e a bonificação leva a 20.
    assert broker_split(entries)["ITSA4"] == (("Inter", Decimal(50)), ("XP", Decimal(50)))


def test_a_sale_bigger_than_the_balance_starts_over() -> None:
    entries = [
        replace(on(date(2026, 1, 1), SELL, 100, "XP"), accepts_shortfall=True),
        on(date(2026, 1, 2), BUY, 100, "Inter"),
        Split(date(2026, 2, 1), "ITSA4", 1, 2),
        on(date(2026, 3, 1), BUY, 200, "Nomad"),
    ]

    assert broker_split(entries)["ITSA4"] == (("Inter", Decimal(50)), ("Nomad", Decimal(50)))


def test_selling_everything_through_another_broker_starts_over() -> None:
    entries = [
        on(date(2026, 1, 1), BUY, 10, "XP"),
        on(date(2026, 1, 2), SELL, 10, "Inter"),
        on(date(2026, 1, 3), BUY, 5, "Inter"),
    ]

    assert broker_split(entries) == {"ITSA4": (("Inter", Decimal(100)),)}


def test_a_bonus_that_opens_the_position_has_no_broker() -> None:
    entries = [
        event(date(2026, 1, 1), CorporateEventKind.BONUS, 10),
        on(date(2026, 2, 1), BUY, 10, "XP"),
    ]

    assert broker_split(entries)["ITSA4"] == ((None, Decimal(50)), ("XP", Decimal(50)))


def test_a_rounding_leftover_is_not_a_broker() -> None:
    entries = [
        on(date(2026, 1, 1), BUY, 3, "XP"),
        on(date(2026, 1, 2), BUY, 3, "Inter"),
        event(date(2026, 2, 1), CorporateEventKind.BONUS, 4),  # fator 5/3
        on(date(2026, 3, 1), SELL, 5, "XP"),
    ]

    assert broker_split(entries) == {"ITSA4": (("Inter", Decimal(100)),)}


def test_many_brokers_and_many_events_stay_cheap() -> None:
    brokers = [on(date(2026, 1, 1), BUY, 1, f"Corretora {n}") for n in range(5_000)]
    events = [event(date(2026, 2, 1), CorporateEventKind.BONUS, 1) for _ in range(5_000)]

    started = perf_counter()
    split = broker_split([*brokers, *events])

    assert len(split["ITSA4"]) == 5_000
    assert perf_counter() - started < 5  # corretora x evento levaria muito mais
