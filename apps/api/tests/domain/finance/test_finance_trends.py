"""Tendências dos gastos: estilo de vida (B6), ano contra ano (C6) e ritmo (C4)."""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.trends import (
    DayTotal,
    Lifestyle,
    Period,
    compare,
    last_closed,
    lifestyle,
    rhythm,
    window_start,
)

FOOD = uuid.UUID(int=1)
PAY = uuid.UUID(int=2)
TODAY = date(2026, 12, 25)
DECEMBER = YearMonth(2026, 12)
NOVEMBER = YearMonth(2026, 11)


def spent(day: str, amount: str, category: uuid.UUID | None = FOOD) -> DayTotal:
    return DayTotal(date.fromisoformat(day), CategoryKind.EXPENSE, category, Decimal(amount))


def earned(day: str, amount: str) -> DayTotal:
    return DayTotal(date.fromisoformat(day), CategoryKind.INCOME, PAY, Decimal(amount))


def year(number: int, months: range, income: str, expense: str) -> list[DayTotal]:
    return [
        item
        for m in months
        for item in (earned(f"{number}-{m:02d}-05", income), spent(f"{number}-{m:02d}-10", expense))
    ]


@pytest.mark.parametrize(
    ("income", "expense", "verdict"),
    [
        ("6000", "4500", Lifestyle.ABSORBED),  # metade do aumento virou gasto
        ("6000", "4499", Lifestyle.SAVED),
        ("6000", "3000", Lifestyle.SAVED),
        ("5000", "4200", Lifestyle.SPENDING_UP),
        ("5200", "4100", Lifestyle.STEADY),  # menos de 5%
        ("4000", "4000", Lifestyle.INCOME_DOWN),
        ("4750", "4800", Lifestyle.INCOME_DOWN),
        ("5000", "3800", Lifestyle.SPENDING_DOWN),
        ("4800", "3900", Lifestyle.STEADY),
    ],
)
def test_lifestyle_compares_with_the_same_months_of_last_year(income, expense, verdict):
    totals = [
        *year(2025, range(6, 12), "5000", "4000"),
        *year(2026, range(6, 12), income, expense),
    ]

    trend = lifestyle(totals, NOVEMBER)

    assert trend is not None
    assert (trend.months, trend.first, trend.last) == (6, YearMonth(2026, 6), NOVEMBER)
    assert (trend.income_before, trend.income_now) == (Decimal("5000.00"), Decimal(income))
    assert (trend.expense_before, trend.expense_now) == (Decimal("4000.00"), Decimal(expense))
    assert trend.verdict is verdict


def test_lifestyle_needs_three_months_in_both_years_and_stops_at_a_gap():
    both = [*year(2025, range(10, 12), "5000", "1"), *year(2026, range(1, 12), "5000", "1")]
    assert lifestyle(both, NOVEMBER) is None

    gap = [*both, *year(2025, range(9, 10), "5000", "1"), *year(2025, range(1, 8), "5000", "1")]
    trend = lifestyle(gap, NOVEMBER)
    assert trend is not None
    assert trend.months == 3


def test_a_month_in_progress_stops_on_the_same_day_last_year():
    totals = [
        spent("2026-12-25", "100"),
        spent("2025-12-25", "60"),
        spent("2025-12-26", "999"),  # depois do mesmo dia
        spent("2025-12-01", "10", None),
        spent("2026-11-30", "999"),
    ]

    result = compare(totals, DECEMBER.first_day(), DECEMBER, TODAY)

    assert result.now == Period(date(2026, 12, 1), date(2026, 12, 25))
    assert result.before == Period(date(2025, 12, 1), date(2025, 12, 25))
    assert [(r.category_id, r.now, r.before) for r in result.rows] == [
        (FOOD, Decimal(100), Decimal(60)),
        (None, Decimal(0), Decimal(10)),
    ]


def test_the_year_so_far_and_february_of_a_leap_year():
    whole = compare([], date(2025, 1, 1), YearMonth(2025, 2), TODAY)
    assert whole.before == Period(date(2024, 1, 1), date(2024, 2, 29))

    leap_day = compare([], date(2028, 2, 1), YearMonth(2028, 2), date(2028, 2, 28))
    assert leap_day.before == Period(date(2027, 2, 1), date(2027, 2, 28))


def test_rhythm_averages_each_weekday_and_day_of_the_month():
    # Setembro a novembro de 2026: 91 dias, 13 de cada dia da semana.
    totals = [
        spent("2026-09-05", "130"),  # sábado
        spent("2026-10-31", "30"),  # sábado, e só outubro tem dia 31
        spent("2026-11-05", "20"),
        earned("2026-11-05", "9999"),
        spent("2026-12-05", "9999"),  # mês em curso
    ]

    found = rhythm(totals, NOVEMBER)

    assert found is not None
    assert found.months == 3
    assert found.weekdays[5] == Decimal("12.31")  # 160 / 13
    assert found.days[4] == Decimal("50.00")  # 150 / 3
    assert found.days[30] == Decimal("30.00")
    assert found.days[0] == 0


def test_rhythm_needs_three_months_and_a_refund_never_goes_negative():
    assert rhythm([spent("2026-10-05", "10")], NOVEMBER) is None
    assert rhythm([], NOVEMBER) is None

    found = rhythm([spent("2026-09-05", "10"), spent("2026-09-06", "-50")], NOVEMBER)
    assert found is not None
    assert min(found.weekdays + found.days) == 0


def test_the_window_covers_both_years():
    assert last_closed(DECEMBER, TODAY) == NOVEMBER
    assert last_closed(YearMonth(2027, 5), TODAY) == NOVEMBER  # mês futuro
    assert last_closed(YearMonth(2026, 3), TODAY) == YearMonth(2026, 2)
    assert window_start(DECEMBER, TODAY) == date(2024, 12, 1)
    assert window_start(YearMonth(2026, 1), TODAY) == date(2024, 1, 1)
