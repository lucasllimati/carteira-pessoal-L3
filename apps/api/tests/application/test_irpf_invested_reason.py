"""Aviso do valor aplicado (caso irpf-007): ressalvas de saldo de partida e histórico."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.application.irpf import (
    INCOMPLETE_HISTORY,
    INVESTED_REASON,
    STARTED_BY_BALANCE,
    _invested_reason,
)
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.fiscal


def entry(day: date, kind: HoldingEntryKind, amount: str) -> HoldingEntry:
    return HoldingEntry(entry_date=day, kind=kind, amount=Money(Decimal(amount), Currency.BRL))


def test_started_by_a_deposit_has_no_caveat() -> None:
    entries = [
        entry(date(2025, 2, 3), HoldingEntryKind.DEPOSIT, "1000"),
        entry(date(2025, 2, 3), HoldingEntryKind.BALANCE, "1000"),
    ]

    assert _invested_reason(entries, incomplete=False) == INVESTED_REASON


def test_started_by_a_balance_says_the_earlier_yield_is_inside() -> None:
    entries = [entry(date(2025, 2, 3), HoldingEntryKind.BALANCE, "5000")]

    assert _invested_reason(entries, incomplete=True) == (
        INVESTED_REASON + STARTED_BY_BALANCE + INCOMPLETE_HISTORY
    )
