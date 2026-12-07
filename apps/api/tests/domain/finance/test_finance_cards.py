"""Cartão de crédito (F2): fatura pelo fechamento, vencimento e parcelas projetadas."""

import time
import uuid
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.finance.budget import BudgetStatus
from carteira.domain.finance.cards import (
    CardEntry,
    add_months,
    invoice_closing_on,
    invoice_of,
    limit_usage,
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


def test_a_first_installment_with_other_cents_does_not_split_the_purchase() -> None:
    """100,00 em 3: 33,34 + 33,33 + 33,33. A 3ª é prevista uma vez só, com o valor da 2ª."""
    projected = project_installments(
        [
            entry("LOJA X PARCELA 1/3", date(2026, 10, 20), "-33.34"),
            entry("LOJA X PARCELA 2/3", date(2026, 11, 20), "-33.33"),
        ]
    )

    assert [(p.number, p.amount) for p in projected] == [(3, Decimal("-33.33"))]


def test_refunds_do_not_project_installments() -> None:
    refund = entry("ESTORNO LOJA X PARCELA 1/3", date(2026, 11, 20), "50.00")

    assert project_installments([refund]) == []


def test_a_bare_fraction_alone_looks_like_a_date_and_projects_nothing() -> None:
    """ "UBER 05/11" é uma data; sem a palavra parcela, só projeta com duas parcelas da compra."""
    assert project_installments([entry("UBER 05/11", date(2026, 11, 5))]) == []
    projected = project_installments(
        [entry("LOJA Y 1/4", date(2026, 10, 2)), entry("LOJA Y 2/4", date(2026, 11, 2))]
    )
    assert [p.number for p in projected] == [3, 4]


def test_the_window_only_projects_what_falls_in_it() -> None:
    entries = [entry("LOJA X PARCELA 1/48", date(2026, 1, 5))]

    window = project_installments(entries, date(2026, 10, 10), date(2026, 11, 10))

    assert [(p.number, p.posted_on) for p in window] == [(11, date(2026, 11, 5))]


@given(st.integers(1, 40), st.integers(0, 30), st.integers(1, 28))
def test_the_window_matches_the_full_projection(last: int, months: int, day: int) -> None:
    """Propriedade: projetar só a janela dá o mesmo que projetar tudo e filtrar."""
    total = 48
    entries = [entry(f"LOJA PARCELA {last}/{total}", date(2026, 1, day))]
    start = add_months(date(2026, 1, 10), months)
    end = add_months(start, 1)

    window = project_installments(entries, start, end)
    full = [p for p in project_installments(entries) if start <= p.posted_on < end]

    assert window == full


def test_reading_a_long_description_is_fast() -> None:
    text = "- " * 10_000 + "LOJA 1/2"
    started = time.perf_counter()

    assert parse_installment(text) == ("LOJA", 1, 2)
    assert time.perf_counter() - started < 0.1


def test_projected_installments_keep_the_category_of_the_latest_one() -> None:
    home, other = uuid.uuid4(), uuid.uuid4()
    entries = [
        CardEntry(date(2026, 10, 20), Decimal("-100.00"), "LOJA X PARCELA 2/4", other),
        CardEntry(date(2026, 11, 20), Decimal("-100.00"), "LOJA X PARCELA 3/4", home),
    ]

    [projected] = project_installments(entries)

    assert (projected.number, projected.category_id) == (4, home)


def test_the_limit_counts_the_debt_and_the_installments_still_to_come() -> None:
    usage = limit_usage(Decimal("5000.00"), debt=Decimal("1200.00"), upcoming=Decimal("2800.00"))

    assert (usage.used, usage.available, usage.pct_used) == (
        Decimal("4000.00"),
        Decimal("1000.00"),
        Decimal("80.0"),
    )
    assert usage.status is BudgetStatus.WARN


def test_a_credit_on_the_card_does_not_free_more_than_the_limit() -> None:
    usage = limit_usage(Decimal("1000.00"), debt=Decimal("-50.00"), upcoming=Decimal(0))

    assert (usage.used, usage.available, usage.status) == (
        Decimal(0),
        Decimal("1000.00"),
        BudgetStatus.OK,
    )


def test_going_past_the_limit_is_over_with_a_negative_available() -> None:
    usage = limit_usage(Decimal("1000.00"), debt=Decimal("900.00"), upcoming=Decimal("300.00"))

    assert (usage.available, usage.status) == (Decimal("-200.00"), BudgetStatus.OVER)


@pytest.mark.parametrize(
    ("purchase", "closing", "due"),
    [
        (date(2028, 2, 10), date(2028, 2, 29), date(2028, 3, 5)),  # bissexto: fecha em 29/02
        (date(2028, 2, 28), date(2028, 2, 29), date(2028, 3, 5)),  # véspera: ainda entra
        (date(2028, 2, 29), date(2028, 3, 29), date(2028, 4, 5)),  # no dia: a seguinte
        (date(2027, 2, 10), date(2027, 2, 28), date(2027, 3, 5)),  # não bissexto: 28/02
        (date(2027, 2, 28), date(2027, 3, 29), date(2027, 4, 5)),  # 28/02 já é o fechamento
        (date(2027, 1, 29), date(2027, 2, 28), date(2027, 3, 5)),  # janeiro pula para 28/02
    ],
)
def test_a_card_closing_on_the_29th_in_february(purchase: date, closing: date, due: date) -> None:
    invoice = invoice_of(purchase, closing_day=29, due_day=5)

    assert (invoice.closing, invoice.due) == (closing, due)


@pytest.mark.parametrize(
    ("year", "closing"),
    [(2028, date(2028, 2, 29)), (2027, date(2027, 2, 28)), (2100, date(2100, 2, 28))],
)
def test_the_march_invoice_of_a_card_closing_on_the_29th(year: int, closing: date) -> None:
    invoice = invoice_closing_on(year, 3, closing_day=29, due_day=5)

    assert (invoice.closing, invoice.due) == (closing, date(year, 3, 5))
