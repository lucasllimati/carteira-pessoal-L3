"""Situação do DARF de um mês: pagamento informado, valor calculado e vencimento."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.darf_payments import DarfPayment, DarfStatus, darf_status

DUE = date(2026, 3, 31)


def paid(principal: str) -> DarfPayment:
    return DarfPayment(date(2026, 3, 20), Decimal(principal), Decimal(0), Decimal(0))


@pytest.mark.parametrize(
    ("darf", "due_date", "payment", "today", "expected"),
    [
        ("0", None, None, date(2026, 4, 1), DarfStatus.NOTHING_DUE),
        ("898.20", DUE, None, date(2026, 3, 31), DarfStatus.DUE),  # vence hoje: ainda a pagar
        ("898.20", DUE, None, date(2026, 4, 1), DarfStatus.OVERDUE),
        ("898.20", DUE, paid("898.20"), date(2026, 4, 1), DarfStatus.PAID),
        ("898.20", DUE, paid("900.00"), date(2026, 4, 1), DarfStatus.PAID),
        ("898.20", DUE, paid("898.19"), date(2026, 4, 1), DarfStatus.PAID_PARTIAL),
        # O ledger mudou depois e o DARF zerou: o pagamento informado continua valendo.
        ("0", None, paid("100.00"), date(2026, 4, 1), DarfStatus.PAID),
    ],
)
def test_darf_status(
    darf: str,
    due_date: date | None,
    payment: DarfPayment | None,
    today: date,
    expected: DarfStatus,
) -> None:
    assert darf_status(Decimal(darf), due_date, payment, today) == expected


def test_total_adds_fine_and_interest_from_the_slip() -> None:
    payment = DarfPayment(date(2026, 5, 8), Decimal("898.20"), Decimal("35.93"), Decimal("8.12"))

    assert payment.total == Decimal("942.25")
