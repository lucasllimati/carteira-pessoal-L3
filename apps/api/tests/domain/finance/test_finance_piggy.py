"""Cofrinho dos gastos do ano: quanto guardar por mês."""

from decimal import Decimal

import pytest

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.piggy import needs_piggy_bank, piggy_bank

NOW = YearMonth(2026, 12)


@pytest.mark.parametrize(
    ("due", "months", "per_month"),
    [
        (YearMonth(2027, 3), 3, "400.00"),  # dezembro, janeiro e fevereiro
        (YearMonth(2027, 1), 1, "1200.00"),
        (YearMonth(2026, 12), 1, "1200.00"),  # vence agora: falta tudo
        (YearMonth(2027, 12), 12, "100.00"),
    ],
)
def test_the_missing_part_is_split_over_the_months_before(
    due: YearMonth, months: int, per_month: str
) -> None:
    found = piggy_bank(Decimal(1200), Decimal(0), saved_for=None, due=due, now=NOW)

    assert (found.months_left, found.per_month) == (months, Decimal(per_month))


def test_what_is_saved_counts_and_the_division_rounds_up() -> None:
    due = YearMonth(2027, 3)

    found = piggy_bank(Decimal(1000), Decimal(900), saved_for=due, due=due, now=NOW)

    assert (found.saved, found.missing, found.per_month) == (900, 100, Decimal("33.34"))


def test_savings_of_the_last_time_do_not_count_for_the_next() -> None:
    found = piggy_bank(Decimal(1000), Decimal(900), saved_for=NOW, due=YearMonth(2027, 12), now=NOW)

    assert (found.saved, found.missing) == (0, 1000)


def test_more_than_needed_asks_for_nothing() -> None:
    due = YearMonth(2027, 3)

    found = piggy_bank(Decimal(100), Decimal(150), saved_for=due, due=due, now=NOW)

    assert (found.missing, found.per_month) == (0, 0)


def test_a_past_expense_is_refused() -> None:
    with pytest.raises(ValueError, match="due"):
        piggy_bank(Decimal(1), Decimal(0), saved_for=None, due=YearMonth(2026, 11), now=NOW)


def test_only_the_monthly_expense_has_no_piggy_bank() -> None:
    assert [needs_piggy_bank(every) for every in (1, 2, 12, None)] == [False, True, True, True]
