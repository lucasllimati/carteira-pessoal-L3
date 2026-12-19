"""Altas rendas da Lei 15.270/2025 (caso altas-rendas-001)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.tax.high_income import (
    DividendPayment,
    dividend_withholding,
    minimum_tax_alert,
)

pytestmark = pytest.mark.fiscal


def _pay(payer: str, day: date, amount: str) -> DividendPayment:
    return DividendPayment(payer=payer, pay_date=day, amount=Decimal(amount))


def test_dividends_above_50k_in_a_month_withhold_10_percent_of_the_total() -> None:
    """Lei 9.250/1995, art. 6º-A (Lei 15.270/2025): 10% sobre o total, somando o mês (§ 2º)."""
    payments = [
        _pay("AAAA", date(2026, 3, 5), "30000.00"),
        _pay("AAAA", date(2026, 3, 20), "25000.00"),
    ]

    alerts = dividend_withholding(payments)

    assert len(alerts) == 1
    assert alerts[0].payer == "AAAA"
    assert alerts[0].month == date(2026, 3, 1)
    assert alerts[0].total == Decimal("55000.00")
    assert alerts[0].withholding == Decimal("5500.00")


def test_exactly_50k_is_not_withheld() -> None:
    """O texto diz "superior a R$ 50.000,00"."""
    assert dividend_withholding([_pay("AAAA", date(2026, 3, 5), "50000.00")]) == []


def test_each_payer_and_month_is_counted_apart() -> None:
    payments = [
        _pay("AAAA", date(2026, 3, 5), "40000.00"),
        _pay("BBBB", date(2026, 3, 5), "40000.00"),
        _pay("AAAA", date(2026, 4, 5), "40000.00"),
    ]

    assert dividend_withholding(payments) == []


def test_before_2026_there_is_no_withholding() -> None:
    assert dividend_withholding([_pay("AAAA", date(2025, 12, 5), "90000.00")]) == []


def test_withholding_rounds_half_cent_up() -> None:
    """Imposto para cima no meio centavo (dúvida 16)."""
    alerts = dividend_withholding([_pay("AAAA", date(2026, 1, 9), "50000.25")])

    assert alerts[0].withholding == Decimal("5000.03")


def test_minimum_tax_needs_more_than_600k() -> None:
    """Lei 9.250/1995, art. 16-A (Lei 15.270/2025): só acima de R$ 600 mil no ano."""
    assert minimum_tax_alert(2026, Decimal("600000.00")) is None


def test_minimum_tax_rate_grows_linearly_up_to_10_percent() -> None:
    """Art. 16-A, § 2º, II: alíquota % = renda / 60.000 - 10."""
    alert = minimum_tax_alert(2026, Decimal("900000.00"))

    assert alert is not None
    assert alert.rate == Decimal("0.05")
    assert alert.threshold == Decimal("600000.00")


def test_minimum_tax_rate_is_10_percent_from_1_2_million() -> None:
    """Art. 16-A, § 2º, I."""
    alert = minimum_tax_alert(2026, Decimal("1500000.00"))

    assert alert is not None
    assert alert.rate == Decimal("0.10")


def test_minimum_tax_rate_is_10_percent_at_exactly_1_2_million() -> None:
    """Art. 16-A, § 2º, I: "iguais ou superiores a R$ 1.200.000,00"."""
    alert = minimum_tax_alert(2026, Decimal("1200000.00"))

    assert alert is not None
    assert alert.rate == Decimal("0.10")


def test_minimum_tax_rate_keeps_fractions() -> None:
    """650.000 / 60.000 - 10 = 0,8333...%: sem arredondar no domínio."""
    alert = minimum_tax_alert(2026, Decimal("650000.00"))

    assert alert is not None
    assert alert.rate.quantize(Decimal("0.000001")) == Decimal("0.008333")


def test_minimum_tax_starts_in_2026() -> None:
    """Exercício de 2027, ano-calendário de 2026."""
    assert minimum_tax_alert(2025, Decimal("2000000.00")) is None
