"""Cartão de crédito (F2): fatura pelo fechamento, vencimento e parcelas projetadas."""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.finance.cards import (
    CardEntry,
    invoice_closing_on,
    invoice_of,
    parse_installment,
    project_installments,
)


@pytest.mark.parametrize(
    ("purchase", "closing", "due"),
    [
        (date(2026, 11, 5), date(2026, 11, 10), date(2026, 11, 17)),  # antes do fechamento
        (date(2026, 11, 10), date(2026, 12, 10), date(2026, 12, 17)),  # no dia: a seguinte
        (date(2026, 11, 25), date(2026, 12, 10), date(2026, 12, 17)),
        (date(2026, 12, 15), date(2027, 1, 10), date(2027, 1, 17)),  # virada do ano
    ],
)
def test_the_invoice_of_a_purchase(purchase: date, closing: date, due: date) -> None:
    invoice = invoice_of(purchase, closing_day=10, due_day=17)

    assert (invoice.closing, invoice.due) == (closing, due)
    assert invoice.month == (due.year, due.month)


def test_a_due_day_before_the_closing_day_falls_next_month() -> None:
    invoice = invoice_of(date(2026, 11, 2), closing_day=25, due_day=5)

    assert (invoice.closing, invoice.due) == (date(2026, 11, 25), date(2026, 12, 5))


def test_days_the_month_does_not_have_become_its_last_day() -> None:
    invoice = invoice_of(date(2027, 2, 3), closing_day=31, due_day=30)

    assert invoice.closing == date(2027, 2, 28)
    assert invoice.due == date(2027, 3, 30)


@given(st.dates(date(2020, 1, 1), date(2030, 12, 31)), st.integers(1, 31), st.integers(1, 31))
def test_a_purchase_is_never_after_its_closing(day: date, closing_day: int, due_day: int) -> None:
    invoice = invoice_of(day, closing_day=closing_day, due_day=due_day)

    assert day < invoice.closing <= invoice.due
    assert (invoice.closing - day).days <= 31


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("LOJA X PARCELA 3/10", ("LOJA X", 3, 10)),
        ("LOJA X PARC 03/10", ("LOJA X", 3, 10)),
        ("LOJA X 3/10", ("LOJA X", 3, 10)),
        ("LOJA X - 3 DE 10", ("LOJA X", 3, 10)),
        ("LOJA X", None),
        ("LOJA X 11/10", None),  # parcela maior que o total
        ("PADARIA 25/11", None),  # parece data: parcela maior que o total
    ],
)
def test_installments_are_read_from_the_description(
    text: str, expected: tuple[str, int, int] | None
) -> None:
    assert parse_installment(text) == expected


def entry(text: str, day: date, amount: str = "-100.00") -> CardEntry:
    return CardEntry(day, Decimal(amount), text)


def test_the_remaining_installments_are_projected_month_by_month() -> None:
    projected = project_installments([entry("LOJA X PARCELA 3/5", date(2026, 11, 20))])

    assert [(p.posted_on, p.number, p.total) for p in projected] == [
        (date(2026, 12, 20), 4, 5),
        (date(2027, 1, 20), 5, 5),
    ]
    assert all(p.amount == Decimal("-100.00") and p.text == "LOJA X" for p in projected)


def test_an_installment_already_there_is_not_projected() -> None:
    projected = project_installments(
        [
            entry("LOJA X PARCELA 3/5", date(2026, 11, 20)),
            entry("LOJA X PARC 04/05", date(2026, 12, 20)),
        ]
    )

    assert [p.number for p in projected] == [5]


def test_the_last_installment_projects_nothing() -> None:
    assert project_installments([entry("LOJA X 5/5", date(2026, 11, 20))]) == []


@given(st.dates(date(2020, 1, 1), date(2030, 12, 31)), st.integers(1, 31), st.integers(1, 31))
def test_the_invoice_due_in_a_month_is_the_one_of_its_purchases(
    day: date, closing_day: int, due_day: int
) -> None:
    """Achar a fatura pelo mês do vencimento dá a mesma que a compra calcula."""
    invoice = invoice_of(day, closing_day=closing_day, due_day=due_day)

    again = invoice_closing_on(*invoice.month, closing_day=closing_day, due_day=due_day)

    assert again == invoice
