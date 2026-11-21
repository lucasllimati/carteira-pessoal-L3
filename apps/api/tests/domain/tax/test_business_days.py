"""Dias úteis do vencimento do DARF (feriados nacionais e fechamentos bancários)."""

from datetime import date

import pytest

from carteira.domain.calendar import YearMonth
from carteira.domain.tax.business_days import easter, is_business_day, last_business_day


@pytest.mark.parametrize(
    ("year", "sunday"),
    [
        (2018, date(2018, 4, 1)),
        (2024, date(2024, 3, 31)),
        (2025, date(2025, 4, 20)),
        (2026, date(2026, 4, 5)),
        (2028, date(2028, 4, 16)),
    ],
)
def test_easter_sunday(year: int, sunday: date) -> None:
    assert easter(year) == sunday


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("month", "expected"),
    [
        (YearMonth(2026, 11), date(2026, 11, 30)),  # segunda-feira comum
        (YearMonth(2026, 5), date(2026, 5, 29)),  # 30 e 31 no fim de semana
        (YearMonth(2028, 2), date(2028, 2, 25)),  # 28 e 29/2/2028 são carnaval
        (YearMonth(2018, 3), date(2018, 3, 29)),  # 30/3/2018 Sexta-feira Santa, 31 sábado
        (YearMonth(2018, 5), date(2018, 5, 30)),  # 31/5/2018 Corpus Christi
        (YearMonth(2026, 12), date(2026, 12, 30)),  # 31/12 sem expediente bancário
    ],
)
def test_last_business_day_skips_weekends_and_bank_closures(
    month: YearMonth, expected: date
) -> None:
    """darf-002. IN RFB 1.585/2015, art. 56, § 5º: último dia útil do mês seguinte."""
    assert last_business_day(month) == expected


def test_national_holidays_are_not_business_days() -> None:
    assert not is_business_day(date(2026, 11, 20))  # Consciência Negra, desde 2024
    assert is_business_day(date(2023, 11, 20))  # antes da Lei 14.759/2023
    assert not is_business_day(date(2026, 9, 7))
    assert is_business_day(date(2026, 9, 8))
