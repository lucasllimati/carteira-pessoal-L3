"""Proventos automáticos: do anúncio da B3 ao provento estimado (bruto, IRRF, líquido)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import Announcement, estimate, ticker_from_isin
from carteira.domain.money import Currency, Money

BRL = Currency.BRL


def jcp(rate: str, *, approved: date | None, pay: date = date(2026, 3, 2)) -> Announcement:
    return Announcement(
        ticker="ITSA4",
        kind=IncomeKind.JCP,
        rate=Decimal(rate),
        com_date=date(2026, 2, 13),
        pay_date=pay,
        approved_on=approved,
        source_ref="BRITSAACNPR7|2026-02-13|2026-03-02|JCP",
    )


@pytest.mark.parametrize(
    ("isin", "ticker"),
    [
        ("BRITSAACNOR0", "ITSA3"),
        ("BRITSAACNPR7", "ITSA4"),
        ("BRPETRACNPA6", "PETR5"),
        ("BRUSIMACNPB8", "USIM6"),
        ("BRTAEECDAM10", "TAEE11"),
        ("BRHGLGCTF004", "HGLG11"),
    ],
)
def test_the_isin_gives_the_ticker(isin: str, ticker: str) -> None:
    assert ticker_from_isin(isin) == ticker


@pytest.mark.parametrize("isin", ["BRHGLGR26M17", "BRITSADBS003", "XX", "", "brITSAACNOR0"])
def test_receipts_rights_and_garbage_have_no_ticker(isin: str) -> None:
    assert ticker_from_isin(isin) is None


@pytest.mark.fiscal
def test_jcp_credited_in_2026_withholds_17_5_percent() -> None:
    """Caso jcp-001: 1.000 ações a R$ 0,0242425 = R$ 24,24 bruto; IRRF 17,5% = R$ 4,24;
    líquido R$ 20,00 (LC 224/2025)."""
    result = estimate(jcp("0.0242425", approved=date(2026, 1, 20)), Decimal(1000))

    assert result is not None
    assert result.gross == Money(Decimal("24.24"), BRL)
    assert result.withheld == Money(Decimal("4.24"), BRL)
    assert result.event.amount == Money(Decimal("20.00"), BRL)
    assert (result.event.ex_date, result.event.quantity) == (date(2026, 2, 13), Decimal(1000))


@pytest.mark.fiscal
def test_jcp_credited_in_2025_and_paid_in_2026_withholds_15_percent() -> None:
    """A alíquota é a da data do crédito (aprovação), não a do pagamento."""
    result = estimate(jcp("0.10", approved=date(2025, 12, 15)), Decimal(1000))

    assert result is not None
    assert (result.gross.amount, result.withheld.amount) == (Decimal("100.00"), Decimal("15.00"))
    assert result.event.amount.amount == Decimal("85.00")


@pytest.mark.fiscal
def test_jcp_without_credit_date_uses_the_payment_date() -> None:
    result = estimate(jcp("0.10", approved=None, pay=date(2026, 3, 2)), Decimal(1000))

    assert result is not None
    assert result.withheld.amount == Decimal("17.50")


def test_dividends_and_fii_income_have_no_withholding() -> None:
    dividend = Announcement(
        ticker="HGLG11",
        kind=IncomeKind.FII_INCOME,
        rate=Decimal("1.17"),
        com_date=date(2026, 10, 30),
        pay_date=date(2026, 11, 16),
        approved_on=date(2026, 10, 30),
        source_ref="BRHGLGCTF004|2026-10-30|2026-11-16|RENDIMENTO",
    )

    result = estimate(dividend, Decimal(30))

    assert result is not None
    assert result.gross == result.event.amount == Money(Decimal("35.10"), BRL)
    assert result.withheld == Money(Decimal("0.00"), BRL)


@pytest.mark.parametrize("quantity", [Decimal(0), Decimal("0.001")])
def test_nothing_without_a_position_or_below_one_cent(quantity: Decimal) -> None:
    assert estimate(jcp("0.0242425", approved=date(2026, 1, 20)), quantity) is None
