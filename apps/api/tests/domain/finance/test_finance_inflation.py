"""Inflação pessoal: o gasto de 12 meses contra os 12 anteriores e o IPCA na mesma conta."""

from decimal import Decimal

import pytest

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.inflation import change_pct, official_change, spending_changes


def test_each_category_changes_by_its_own_total_and_the_biggest_comes_first() -> None:
    year = [Decimal(1)] * 12
    table = {
        "mercado": [v * 100 for v in year] + [v * 110 for v in year],
        "aluguel": [v * 1000 for v in year] + [v * 1050 for v in year],
        "nova": [Decimal(0)] * 12 + year,
        "parada": year + [Decimal(0)] * 12,
        "nada": [Decimal(0)] * 24,
    }

    found = spending_changes(table)

    assert [(c.key, c.pct) for c in found] == [
        ("aluguel", 5),
        ("mercado", 10),
        ("nova", None),
        ("parada", -100),
    ]


def test_a_refund_bigger_than_the_year_counts_as_nothing() -> None:
    [found] = spending_changes({"x": [Decimal(-5)] * 12 + [Decimal(2)] * 12})

    assert (found.before, found.now, found.pct) == (0, 24, None)


def test_the_table_needs_two_years() -> None:
    with pytest.raises(ValueError, match="24"):
        spending_changes({"x": [Decimal(1)] * 12})


def test_steady_prices_and_steady_inflation() -> None:
    first = YearMonth(2026, 1)
    months = [first.shift(n) for n in range(-12, 12)]

    assert official_change(dict.fromkeys(months, Decimal(0)), first) == 0
    # Com a mesma taxa todo mês, a média de um ano contra a do anterior é a taxa de 12 meses.
    steady = official_change(dict.fromkeys(months, Decimal(1)), first)
    assert steady is not None
    assert round(steady, 6) == round((Decimal("1.01") ** 12 - 1) * 100, 6)


def test_a_missing_month_gives_no_official_number() -> None:
    first = YearMonth(2026, 1)
    months = [first.shift(n) for n in range(-11, 12)]

    assert official_change(dict.fromkeys(months, Decimal(1)), first) is None


def test_no_spending_before_gives_no_percentage() -> None:
    assert change_pct(Decimal(0), Decimal(10)) is None
