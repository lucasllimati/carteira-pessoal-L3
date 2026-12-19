"""JCP a receber em 31/12 (dúvida 30, caso jcp-002): lembrete sem código."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.irpf import JcpMoved, jcp_receivables
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass

pytestmark = pytest.mark.fiscal


def moved(credit: date, pay: date, amount: str = "15.00") -> JcpMoved:
    return JcpMoved("ITSA4", pay, credit, Money(Decimal(amount), Currency.BRL))


def test_credited_this_year_and_paid_next_is_a_reminder_without_a_code() -> None:
    (item,) = jcp_receivables([moved(date(2025, 12, 20), date(2026, 1, 15))], 2025)

    assert (item.name, item.asset_class, item.currency) == (
        "ITSA4",
        AssetClass.ACOES,
        Currency.BRL,
    )
    assert item.code_hint is None
    assert item.receivable == Money(Decimal("15.00"), Currency.BRL)
    assert "20/12/2025" in item.reason
    assert "15/01/2026" in item.reason
    assert item.reason.endswith("Confira com um contador; regras podem mudar.")


def test_the_year_of_the_payment_has_no_reminder() -> None:
    """Em 31/12/2026 o JCP já foi pago: não há valor a receber."""
    assert jcp_receivables([moved(date(2025, 12, 20), date(2026, 1, 15))], 2026) == []
