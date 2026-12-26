"""Sugestões de reembolso: o que combina, o que não combina e o troco."""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.finance.matching import Side, is_change, reason_for, suggest

D = Decimal


def side(left: str, on: str = "2026-11-10", text: str = "X", missing: str = "0") -> Side:
    return Side(uuid.uuid4(), text, date.fromisoformat(on), D(left), D(missing))


@pytest.mark.parametrize(
    ("income", "expense", "expected"),
    [
        ("80.00", "79.90", "amount"),  # arredondou a conta
        ("500.00", "1500.00", "amount"),  # um terço
        ("33.33", "100.00", "amount"),
        ("480.00", "1500.00", None),
        ("3.00", "2.00", None),  # um real a mais em valor pequeno não é folga
    ],
)
def test_the_amount_has_to_fit(income: str, expense: str, expected: str | None) -> None:
    assert reason_for(side(income), side(expense), set()) == expected


@pytest.mark.parametrize(
    ("spent_on", "expected"),
    [
        ("2026-10-26", "amount"),
        ("2026-10-25", None),
        ("2026-11-15", "amount"),
        ("2026-11-16", None),
    ],
)
def test_the_amount_only_counts_near_the_date(spent_on: str, expected: str | None) -> None:
    assert reason_for(side("80"), side("80", spent_on), set()) == expected


def test_what_was_paid_back_before_is_suggested_again() -> None:
    habits = {("PIX GERSON", "TELECOM")}
    income = side("60.00", text="PIX GERSON")
    assert reason_for(income, side("79.90", "2026-10-08", "TELECOM"), habits) == "habit"
    assert reason_for(income, side("79.90", "2026-10-08", "OUTRA"), habits) is None
    assert reason_for(income, side("30.00", "2026-10-08", "TELECOM"), habits) is None


def test_a_split_expense_comes_first_and_runs_out() -> None:
    split = side("1500.00", "2026-08-01", missing="1000.00")
    whole = side("500.00")
    first, second, third = side("500.00"), side("500.00"), side("500.00")

    found = suggest([first, second, third], [whole, split], set())

    assert [(s.income_id, s.expense_id, s.reason) for s in found] == [
        (first.id, split.id, "shared"),
        (second.id, split.id, "shared"),
        (third.id, whole.id, "amount"),
    ]


def test_one_expense_is_not_suggested_twice_in_full() -> None:
    assert len(suggest([side("80.00"), side("80.00")], [side("79.90")], set())) == 1


@pytest.mark.parametrize(
    ("amount", "left", "expected"),
    [("80", "0.10", True), ("80", "4.00", True), ("80", "4.01", False), ("1000", "5.01", False)],
)
def test_change_is_small_in_reais_and_in_share(amount: str, left: str, expected: bool) -> None:
    assert is_change(D(amount), D(left)) is expected
