"""Número mágico: unidades necessárias para o rendimento comprar mais uma."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.magic import (
    MAX_MAGIC,
    income_bases,
    magic_number,
    monthly_income,
)

TODAY = date(2026, 12, 5)


def paid(
    day: date,
    amount: str,
    quantity: str | None = "100",
    kind: IncomeKind = IncomeKind.FII_INCOME,
) -> IncomeEvent:
    return IncomeEvent(
        pay_date=day,
        ticker="MXRF11",
        kind=kind,
        amount=Money(Decimal(amount), Currency.BRL),
        quantity=None if quantity is None else Decimal(quantity),
    )


@pytest.mark.parametrize(
    ("price", "income", "periods", "expected"),
    [
        ("10", "0.10", 1, 100),
        ("10.01", "0.10", 1, 101),
        # 1,00 por unidade em 12 meses, preço 1,00: exatamente 12, nunca 13.
        ("1", "1", 12, 12),
        ("1", "1", 7, 7),
        ("0.05", "0.10", 1, 1),
    ],
)
def test_the_magic_number_rounds_up_to_whole_units(
    price: str, income: str, periods: int, expected: int
) -> None:
    assert magic_number(Decimal(price), Decimal(income), periods) == expected


@pytest.mark.parametrize(("price", "income"), [("0", "1"), ("10", "0"), ("-1", "1")])
def test_without_price_or_income_there_is_no_magic_number(price: str, income: str) -> None:
    assert magic_number(Decimal(price), Decimal(income)) is None


def test_a_meaningless_magic_number_is_not_shown() -> None:
    assert magic_number(Decimal(MAX_MAGIC), Decimal("0.5")) is None


def test_the_year_average_divides_by_the_current_month() -> None:
    events = [paid(date(2026, month, 15), "10") for month in (1, 2, 3)]
    events.append(paid(date(2025, 12, 15), "99"))

    bases = income_bases(events, today=TODAY, quantity_now=Decimal(100))

    assert bases.year_average is not None
    assert (bases.year_average.total, bases.year_average.periods) == (Decimal("0.3"), 12)
    assert bases.year_average.per_period == Decimal("0.025")
    assert bases.months_paid == 3


def test_twelve_months_is_a_rolling_window() -> None:
    events = [paid(date(2025, 12, 5), "50"), paid(date(2025, 12, 6), "12")]

    bases = income_bases(events, today=TODAY, quantity_now=Decimal(100))

    assert bases.twelve_months is not None
    assert (bases.twelve_months.total, bases.twelve_months.periods) == (Decimal("0.12"), 12)
    assert bases.year_average is None  # nada pago em 2026


def test_the_last_payment_adds_every_line_of_that_day() -> None:
    day = date(2026, 11, 20)
    events = [
        paid(date(2026, 10, 20), "30"),
        paid(day, "5", kind=IncomeKind.DIVIDEND),
        paid(day, "3", kind=IncomeKind.JCP),
    ]

    bases = income_bases(events, today=TODAY, quantity_now=Decimal(100))

    assert bases.last_payment is not None
    assert (bases.last_payment.total, bases.last_payment.periods) == (Decimal("0.08"), 1)
    assert bases.last_paid_on == day


def test_a_payment_older_than_a_year_is_not_a_last_payment() -> None:
    bases = income_bases([paid(date(2025, 1, 10), "10")], today=TODAY, quantity_now=Decimal(100))

    assert (bases.last_payment, bases.last_paid_on) == (None, None)


def test_future_and_one_off_income_stay_out() -> None:
    events = [
        paid(date(2026, 12, 20), "10"),
        paid(date(2026, 3, 10), "10", kind=IncomeKind.OTHER),
    ]

    bases = income_bases(events, today=TODAY, quantity_now=Decimal(100))

    assert (bases.year_average, bases.twelve_months, bases.last_payment) == (None, None, None)
    assert bases.months_paid == 0


def test_a_payment_without_quantity_uses_the_current_one() -> None:
    bases = income_bases(
        [paid(date(2026, 5, 10), "20", quantity=None)], today=TODAY, quantity_now=Decimal(200)
    )

    assert bases.last_payment is not None
    assert bases.last_payment.total == Decimal("0.1")


def test_monthly_income_lists_every_month_since_january() -> None:
    events = [paid(date(2026, 1, 15), "10"), paid(date(2026, 3, 15), "20")]

    months = monthly_income(events, today=date(2026, 3, 20), quantity_now=Decimal(100))

    assert [(m.month, m.per_unit) for m in months] == [
        (date(2026, 1, 1), Decimal("0.1")),
        (date(2026, 2, 1), Decimal(0)),
        (date(2026, 3, 1), Decimal("0.2")),
    ]
    averages = [None if m.average is None else m.average.per_period for m in months]
    assert averages == [Decimal("0.1"), Decimal("0.05"), Decimal("0.1")]


def test_months_before_the_first_payment_have_no_average() -> None:
    months = monthly_income(
        [paid(date(2026, 2, 15), "10")], today=date(2026, 2, 20), quantity_now=Decimal(100)
    )

    assert months[0].average is None
    assert months[1].average is not None
    assert months[1].average.periods == 2


def test_an_income_far_above_the_price_still_needs_one_unit() -> None:
    assert magic_number(Decimal("0.00000001"), Decimal(100000)) == 1
