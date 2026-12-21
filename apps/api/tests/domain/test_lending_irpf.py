"""Dúvida 23 (caso aluguel-001): a remuneração do aluguel de quem emprestou, no IRPF."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.lending import LendingRecord, YearTotal, year_total

pytestmark = pytest.mark.fiscal


def record(
    settled_on: date, gross: str, withheld: str, net: str, *, lender: bool = True
) -> LendingRecord:
    return LendingRecord(
        ref=f"c-{settled_on}-{gross}",
        lender=lender,
        ticker="ITSA4",
        due_on=settled_on,
        settled_on=settled_on,
        rate=Decimal("1.5"),
        open=0,
        gross=Decimal(gross),
        withheld=Decimal(withheld),
        net=Decimal(net),
    )


def test_the_year_sums_what_the_lender_received_net_of_the_withholding() -> None:
    records = [
        record(date(2025, 3, 10), "40.00", "-9.00", "31.00"),
        record(date(2025, 11, 4), "20.00", "-4.50", "15.50"),
        record(date(2026, 1, 5), "10.00", "-2.25", "7.75"),
        # Quem tomou emprestado paga a remuneração: não é rendimento.
        record(date(2025, 6, 2), "99.00", "0.00", "-99.00", lender=False),
    ]

    assert year_total(records, 2025) == YearTotal(
        2025, 2, Decimal("60.00"), Decimal("13.50"), Decimal("46.50")
    )


def test_the_net_is_the_note_net_after_fees_too() -> None:
    """O líquido é o "Valor líquido" da nota: já sem o IRRF e os emolumentos."""
    total = year_total([record(date(2026, 5, 4), "8.00", "-1.71", "5.89")], 2026)

    assert total == YearTotal(2026, 1, Decimal("8.00"), Decimal("1.71"), Decimal("5.89"))


def test_a_year_without_settlements_has_nothing_to_declare() -> None:
    assert year_total([record(date(2025, 3, 10), "40.00", "-9.00", "31.00")], 2024) is None
