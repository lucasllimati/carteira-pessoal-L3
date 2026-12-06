"""Patrimônio mês a mês: investimentos pelo custo, pelo valor informado, contas e cartões."""

from datetime import date
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.money import Currency, Money
from carteira.domain.net_worth import AccountHistory, net_worth_by_month

MONTHS = [YearMonth(2026, 9), YearMonth(2026, 10), YearMonth(2026, 11)]


def entry(day: str, kind: HoldingEntryKind, amount: str) -> HoldingEntry:
    return HoldingEntry(date.fromisoformat(day), kind, Money(Decimal(amount), Currency.BRL))


def test_each_month_closes_with_what_was_there_at_its_end() -> None:
    bank = AccountHistory(
        card=False,
        opening_date=date(2026, 10, 1),
        opening=Decimal("100.00"),
        flows={YearMonth(2026, 10): Decimal("50.00"), YearMonth(2026, 11): Decimal("-20.00")},
    )
    card = AccountHistory(
        card=True,
        opening_date=date(2026, 9, 1),
        opening=Decimal("0.00"),
        flows={YearMonth(2026, 11): Decimal("-300.00")},
    )
    holding = [
        entry("2026-09-10", HoldingEntryKind.DEPOSIT, "1000.00"),
        entry("2026-10-31", HoldingEntryKind.BALANCE, "1010.00"),
    ]

    points = net_worth_by_month(
        MONTHS,
        today=date(2026, 11, 15),
        invested={YearMonth(2026, 9): Decimal("500.00"), YearMonth(2026, 11): Decimal("700.00")},
        holdings=[holding],
        accounts=[bank, card],
    )

    found = [
        f"{p.month} {p.invested} {p.holdings} {p.accounts} {p.cards} {p.total}" for p in points
    ]
    assert found == [
        "2026-09 500.00 1000.00 0.00 0.00 1500.00",
        "2026-10 500.00 1010.00 150.00 0.00 1660.00",
        "2026-11 700.00 1010.00 130.00 -300.00 1540.00",
    ]


def test_flows_before_the_series_count_in_the_balance() -> None:
    bank = AccountHistory(
        card=False,
        opening_date=date(2025, 1, 1),
        opening=Decimal("10.00"),
        flows={YearMonth(2025, 5): Decimal("5.00")},
    )

    [point] = net_worth_by_month(
        MONTHS[-1:], today=date(2026, 11, 15), invested={}, holdings=[], accounts=[bank]
    )

    assert point.total == Decimal("15.00")


def test_card_purchases_before_the_opening_date_count_as_debt() -> None:
    """Cartão: toda compra importada conta; o saldo inicial só vale desde o mês dele."""
    card = AccountHistory(
        card=True,
        opening_date=date(2026, 10, 1),
        opening=Decimal("-40.00"),
        flows={YearMonth(2026, 9): Decimal("-100.00"), YearMonth(2026, 11): Decimal("60.00")},
    )

    points = net_worth_by_month(
        MONTHS, today=date(2026, 11, 15), invested={}, holdings=[], accounts=[card]
    )

    assert [(str(p.month), p.cards) for p in points] == [
        ("2026-09", Decimal("-100.00")),
        ("2026-10", Decimal("-140.00")),
        ("2026-11", Decimal("-80.00")),
    ]


def test_the_series_turns_the_year_without_losing_the_balance() -> None:
    bank = AccountHistory(
        card=False,
        opening_date=date(2026, 11, 1),
        opening=Decimal("100.00"),
        flows={YearMonth(2026, 12): Decimal("-30.00"), YearMonth(2027, 1): Decimal("10.00")},
    )
    months = [YearMonth(2026, 11), YearMonth(2026, 12), YearMonth(2027, 1)]

    points = net_worth_by_month(
        months, today=date(2027, 1, 20), invested={}, holdings=[], accounts=[bank]
    )

    assert [(str(p.month), p.accounts) for p in points] == [
        ("2026-11", Decimal("100.00")),
        ("2026-12", Decimal("70.00")),
        ("2027-01", Decimal("80.00")),
    ]
