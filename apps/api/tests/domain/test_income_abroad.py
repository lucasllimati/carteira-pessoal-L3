"""Proventos em dólar: a estimativa desconta os 30% retidos nos EUA (caso exterior-004)."""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.income import IncomeEvent, IncomeKind, PerShareRow, net_of, rescale
from carteira.domain.income_check import (
    CheckItem,
    CheckStatus,
    DateProposal,
    ProviderDividend,
    check_ticker,
    propose_dates,
)
from carteira.domain.income_estimates import withheld_abroad
from carteira.domain.money import Currency, Money

USD = Currency.USD
EX = date(2026, 3, 2)
DIVIDENDS = [ProviderDividend(EX, Decimal("0.50"))]
HELD = {EX: Decimal(100)}


def usd(amount: str) -> Money:
    return Money(Decimal(amount), USD)


def paid(amount: str) -> IncomeEvent:
    return IncomeEvent(date(2026, 3, 20), "ZZZZ", IncomeKind.DIVIDEND, usd(amount))


def check(*amounts: str) -> list[CheckItem]:
    recorded = [paid(a) for a in amounts]
    return check_ticker("ZZZZ", USD, DIVIDENDS, HELD, recorded, start=date(2026, 1, 1))


def propose(amount: str) -> list[DateProposal]:
    return propose_dates("ZZZZ", USD, DIVIDENDS, HELD, [paid(amount)])


@pytest.mark.fiscal
def test_only_dollars_have_tax_withheld_abroad() -> None:
    assert withheld_abroad(USD, EX) == Decimal("0.30")
    assert withheld_abroad(USD, date(1999, 12, 31)) == Decimal("0.30")
    assert withheld_abroad(Currency.BRL, EX) == 0


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("gross", "net"),
    [("50.00", "35.00"), ("0.05", "0.03"), ("0.15", "0.11"), ("0.01", "0.01"), ("3.33", "2.33")],
)
def test_tax_is_rounded_to_cents_half_even(gross: str, net: str) -> None:
    assert net_of(Decimal(gross), Decimal("0.30")) == Decimal(net)


def test_missing_dollar_income_is_expected_net_with_the_gross_beside_it() -> None:
    [item] = check()
    assert (item.status, item.expected, item.gross) == (
        CheckStatus.MISSING,
        usd("35.00"),
        usd("50.00"),
    )


def test_net_or_gross_typed_by_the_person_matches() -> None:
    assert check("35.00") == []
    assert check("50.00") == []
    assert [item.status for item in check("42.00")] == [CheckStatus.DIFFERENT]


def test_date_is_proposed_from_the_net_and_from_the_gross() -> None:
    [net], [gross] = propose("35.00"), propose("50.00")
    assert (net.ex_date, net.expected, net.gross) == (EX, usd("35.00"), usd("50.00"))
    assert (gross.ex_date, gross.expected, gross.gross) == (EX, usd("50.00"), None)
    assert propose("42.00") == []


def test_rescale_keeps_the_net_and_the_gross_together() -> None:
    row = PerShareRow(
        uuid.uuid4(), "ZZZZ", EX, Decimal("0.50"), Decimal(100), Decimal("35.00"), Decimal("0.30")
    )
    [change] = rescale([row], {("ZZZZ", EX): Decimal(200)}).changes
    assert (change.amount, change.gross) == (Decimal("70.00"), Decimal("100.00"))
    assert rescale([row], {("ZZZZ", EX): Decimal(100)}).changes == []
