"""Mês com extrato incompleto (D18): começo tarde, fim cedo, buraco e o que não marca."""

import uuid
from datetime import date

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.coverage import ImportedMonth, incomplete_months

BANK = uuid.UUID(int=1)
TODAY = date(2026, 12, 25)
MONTHS = [YearMonth(2026, m) for m in range(7, 13)]


def month(number: int, first: int = 2, last: int = 29) -> ImportedMonth:
    return ImportedMonth(BANK, date(2026, number, first), date(2026, number, last))


def marked(*items: ImportedMonth, balance: date | None = None) -> list[str]:
    found = incomplete_months(items, {BANK: balance}, MONTHS, TODAY)
    assert all(accounts == [BANK] for accounts in found.values())
    return [str(m) for m in found]


def test_whole_months_are_not_marked_nor_the_running_one() -> None:
    assert marked(*(month(n) for n in range(7, 12)), month(12, 1, 10)) == []


def test_a_statement_that_starts_late_marks_only_its_first_month() -> None:
    assert marked(month(9, 15), month(10), month(11)) == ["2026-09"]


def test_a_statement_that_stops_marks_from_there_on() -> None:
    assert marked(month(8), month(9), month(10, 2, 12)) == ["2026-10", "2026-11"]


def test_the_balance_date_from_the_bank_extends_the_coverage() -> None:
    assert marked(month(10), month(11, 2, 12), balance=date(2026, 11, 30)) == []


def test_a_month_without_entries_between_two_is_a_hole() -> None:
    assert marked(month(9), month(11)) == ["2026-10"]


def test_two_quiet_months_in_a_covered_account_are_not_a_hole() -> None:
    assert marked(month(8), month(11)) == []


def test_an_account_out_of_the_list_is_ignored() -> None:
    assert incomplete_months([month(9, 15)], {}, MONTHS, TODAY) == {}
