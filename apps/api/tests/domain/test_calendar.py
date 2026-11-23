from datetime import date

import pytest

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import InvalidTransactionError


def test_year_month_from_date_and_text() -> None:
    month = YearMonth.from_date(date(2026, 3, 31))

    assert month == YearMonth(2026, 3)
    assert str(month) == "2026-03"
    assert YearMonth.parse("2026-03") == month


def test_year_month_navigation_crosses_years() -> None:
    assert YearMonth(2025, 12).next() == YearMonth(2026, 1)
    assert YearMonth(2026, 1).previous() == YearMonth(2025, 12)
    assert YearMonth(2026, 1).shift(-13) == YearMonth(2024, 12)


def test_year_month_first_and_last_day() -> None:
    assert YearMonth(2024, 2).first_day() == date(2024, 2, 1)
    assert YearMonth(2024, 2).last_day() == date(2024, 2, 29)
    assert YearMonth(2026, 12).last_day() == date(2026, 12, 31)


def test_year_month_orders_chronologically() -> None:
    assert sorted([YearMonth(2026, 1), YearMonth(2025, 12), YearMonth(2025, 2)]) == [
        YearMonth(2025, 2),
        YearMonth(2025, 12),
        YearMonth(2026, 1),
    ]


@pytest.mark.parametrize(("year", "month"), [(2026, 0), (2026, 13), (1899, 5), (10000, 1)])
def test_year_month_rejects_invalid_values(year: int, month: int) -> None:
    with pytest.raises(InvalidTransactionError):
        YearMonth(year, month)


@pytest.mark.parametrize("text", ["2026-3", "2026/03", "março", "", "2026-13"])
def test_year_month_parse_rejects_bad_text(text: str) -> None:
    with pytest.raises(InvalidTransactionError):
        YearMonth.parse(text)


def test_month_range_is_inclusive_and_empty_when_reversed() -> None:
    assert month_range(YearMonth(2025, 11), YearMonth(2026, 2)) == [
        YearMonth(2025, 11),
        YearMonth(2025, 12),
        YearMonth(2026, 1),
        YearMonth(2026, 2),
    ]
    assert month_range(YearMonth(2026, 2), YearMonth(2026, 1)) == []


# 2026-02 com dígitos de largura total (U+FF10 a U+FF19).
FULLWIDTH_MONTH = "".join(chr(0xFF10 + int(d)) if d.isdigit() else d for d in "2026-02")


def test_year_month_parse_accepts_only_ascii_digits() -> None:
    with pytest.raises(InvalidTransactionError):
        YearMonth.parse(FULLWIDTH_MONTH)
