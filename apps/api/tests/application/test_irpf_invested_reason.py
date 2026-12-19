"""Aviso do valor aplicado (caso irpf-007): ressalvas de saldo de partida e histórico,
olhando só até 31/12 do ano pedido."""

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


END_2025 = date(2025, 12, 31)
DEPOSIT, BALANCE, WITHDRAWAL = (
    HoldingEntryKind.DEPOSIT,
    HoldingEntryKind.BALANCE,
    HoldingEntryKind.WITHDRAWAL,
)


def reason(entries: list[HoldingEntry]) -> str:
    return _invested_reason(entries, Currency.BRL, END_2025)


def test_started_by_a_deposit_has_no_caveat() -> None:
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000"),
        entry(date(2025, 2, 3), BALANCE, "1000"),
    ]

    assert reason(entries) == INVESTED_REASON


def test_started_by_a_balance_says_the_earlier_yield_is_inside() -> None:
    entries = [entry(date(2025, 2, 3), BALANCE, "5000")]

    assert reason(entries) == INVESTED_REASON + STARTED_BY_BALANCE


def test_restarted_by_a_balance_after_being_emptied_also_warns() -> None:
    """Zerado e recomeçado por um saldo: esse saldo conta como aplicado, com o aviso."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000"),
        entry(date(2025, 5, 2), WITHDRAWAL, "1000"),
        entry(date(2025, 9, 1), BALANCE, "800"),
    ]

    assert reason(entries) == INVESTED_REASON + STARTED_BY_BALANCE


def test_a_balance_start_that_was_emptied_no_longer_warns() -> None:
    entries = [
        entry(date(2025, 2, 3), BALANCE, "1000"),
        entry(date(2025, 5, 2), WITHDRAWAL, "1000"),
        entry(date(2025, 9, 1), DEPOSIT, "800"),
    ]

    assert reason(entries) == INVESTED_REASON


def test_a_redemption_without_capital_warns_about_incomplete_history() -> None:
    entries = [
        entry(date(2025, 2, 3), WITHDRAWAL, "300"),
        entry(date(2025, 3, 3), DEPOSIT, "1000"),
    ]

    assert reason(entries) == INVESTED_REASON + INCOMPLETE_HISTORY


def test_what_happens_after_the_year_does_not_change_the_caveats() -> None:
    """Resgate sem capital em 2026 não afeta 31/12/2025."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000"),
        entry(date(2026, 1, 5), WITHDRAWAL, "1000"),
        entry(date(2026, 2, 5), WITHDRAWAL, "50"),
        entry(date(2026, 3, 5), BALANCE, "700"),
    ]

    assert reason(entries) == INVESTED_REASON
