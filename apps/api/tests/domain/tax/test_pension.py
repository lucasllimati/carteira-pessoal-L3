"""Previdência privada (previdencia-001) e datas do ano (datas-001)."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.tax.pension import (
    BracketTotal,
    Contribution,
    NextDrop,
    by_bracket,
    deduction_room,
)
from carteira.domain.tax.year_calendar import RETURN_WINDOWS, year_dates

pytestmark = pytest.mark.fiscal
D = Decimal
TODAY = date(2026, 12, 15)


@pytest.mark.parametrize(
    ("income", "paid", "room", "excess"),
    [
        ("100000.00", "10000.00", "2000.00", "0"),  # exemplo 1 da pergunta 335: limite 12.000
        ("100000.00", "12000.00", "0", "0"),
        ("100000.00", "12000.01", "0", "0.01"),
        ("0.00", "500.00", "0", "500.00"),
        ("100.09", "0", "12.01", "0"),  # 12,0108: trunca, nunca sugere a mais
    ],
)
def test_pgbl_deducts_up_to_12_percent(income: str, paid: str, room: str, excess: str) -> None:
    """previdencia-001. Lei 9.532/1997, art. 11; Perguntão IRPF 2026, pergunta 335."""
    found = deduction_room(D(income), D(paid), TODAY)
    assert (found.room, found.excess) == (D(room), D(excess))


@pytest.mark.parametrize(
    ("paid", "rate"),
    [
        ("2026-12-15", "0.35"),
        ("2024-12-15", "0.35"),  # exatamente 2 anos: "inferior ou igual"
        ("2024-12-14", "0.30"),
        ("2022-12-14", "0.25"),
        ("2020-12-14", "0.20"),
        ("2018-12-14", "0.15"),
        ("2016-12-15", "0.15"),
        ("2016-12-14", "0.10"),
    ],
)
def test_rate_falls_with_the_age_of_each_contribution(paid: str, rate: str) -> None:
    """previdencia-001. Lei 11.053/2004, art. 1º; Perguntão IRPF 2026, pergunta 187."""
    totals, _ = by_bracket([Contribution(date.fromisoformat(paid), D(100))], TODAY)
    assert totals == [BracketTotal(D(rate), D(100))]


def test_contributions_are_grouped_and_the_next_drop_is_the_first() -> None:
    paid = [
        Contribution(date(2026, 1, 10), D(100)),
        Contribution(date(2025, 2, 1), D(50)),
        Contribution(date(2010, 1, 1), D(900)),
    ]
    totals, drop = by_bracket(paid, TODAY)
    assert totals == [BracketTotal(D("0.35"), D(150)), BracketTotal(D("0.10"), D(900))]
    assert drop == NextDrop(date(2027, 2, 2), D("0.30"), D(50))


def test_a_leap_day_and_old_contributions() -> None:
    _, drop = by_bracket([Contribution(date(2024, 2, 29), D(1))], date(2025, 1, 1))
    assert drop is not None
    assert drop.day == date(2026, 3, 1)
    assert by_bracket([Contribution(date(2000, 1, 1), D(1))], TODAY)[1] is None


def test_the_next_dates_of_the_year() -> None:
    """datas-001. Perguntão IRPF 2026, perguntas 021 e 055."""
    found = year_dates(TODAY)
    assert found.statements_due == date(2027, 2, 26)  # 28/02/2027 é domingo
    assert (found.return_year, found.window) == (2027, None)  # não divulgado: não inventa
    assert found.previous == RETURN_WINDOWS[0]
    assert found.pension_last_day == date(2026, 12, 30)  # 31/12 não tem expediente bancário


def test_the_day_itself_still_counts() -> None:
    assert year_dates(date(2026, 2, 27)).statements_due == date(2026, 2, 27)
    assert year_dates(date(2026, 2, 28)).statements_due == date(2027, 2, 26)
    may = year_dates(date(2026, 5, 29))
    assert may.window is not None
    assert (may.return_year, may.window.end) == (2026, date(2026, 5, 29))
    assert year_dates(date(2026, 5, 30)).return_year == 2027
    assert year_dates(date(2026, 12, 31)).pension_last_day == date(2027, 12, 30)
