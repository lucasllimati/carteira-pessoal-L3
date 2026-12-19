"""Avisos de altas rendas no relatório anual (caso altas-rendas-001; dúvida 2)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.high_income import high_income
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass

pytestmark = pytest.mark.fiscal

CLASSES = {
    "AAAA3": AssetClass.ACOES,
    "AAAA4": AssetClass.ACOES,
    "FIIX11": AssetClass.FIIS,
    "BBBB3": AssetClass.ACOES,
}


def _event(
    ticker: str, day: date, amount: str, kind: IncomeKind = IncomeKind.DIVIDEND
) -> IncomeEvent:
    return IncomeEvent(
        pay_date=day, ticker=ticker, kind=kind, amount=Money(Decimal(amount), Currency.BRL)
    )


def test_two_share_classes_of_the_same_company_add_up() -> None:
    """Lei 9.250/1995, art. 6º-A: a mesma empresa, mesmo com ON e PN."""
    events = [
        _event("AAAA3", date(2026, 5, 10), "30000.00"),
        _event("AAAA4", date(2026, 5, 10), "30000.00"),
    ]

    result = high_income(events, CLASSES, Decimal(0), 2026)

    assert [(a.payer, a.total, a.withholding) for a in result.withholding] == [
        ("AAAA", Decimal("60000.00"), Decimal("6000.00"))
    ]


def test_jcp_and_fii_income_do_not_count_for_the_monthly_withholding() -> None:
    """O art. 6º-A fala só de lucros e dividendos; FII não é empresa pagadora de dividendo."""
    events = [
        _event("AAAA3", date(2026, 5, 10), "60000.00", IncomeKind.JCP),
        _event("FIIX11", date(2026, 5, 10), "60000.00", IncomeKind.FII_INCOME),
    ]

    result = high_income(events, CLASSES, Decimal(0), 2026)

    assert result.withholding == []


def test_other_years_are_left_out() -> None:
    events = [_event("AAAA3", date(2027, 1, 10), "60000.00")]

    result = high_income(events, CLASSES, Decimal(0), 2026)

    assert result.withholding == []


def test_minimum_tax_base_adds_dividends_jcp_and_stock_gains_but_not_fii_income() -> None:
    """Art. 16-A, § 1º: ganho em bolsa fica na base; rendimento de FII sai (inciso X)."""
    events = [
        _event("BBBB3", date(2026, 2, 10), "400000.00"),
        _event("BBBB3", date(2026, 8, 10), "100000.00", IncomeKind.JCP),
        _event("FIIX11", date(2026, 5, 10), "900000.00", IncomeKind.FII_INCOME),
    ]

    result = high_income(events, CLASSES, Decimal("150000.00"), 2026)

    assert result.minimum_tax is not None
    assert result.minimum_tax.base == Decimal("650000.00")


def test_below_the_limit_there_is_no_minimum_tax_alert() -> None:
    events = [_event("BBBB3", date(2026, 2, 10), "100000.00")]

    result = high_income(events, CLASSES, Decimal("100000.00"), 2026)

    assert result.minimum_tax is None
