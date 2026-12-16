from datetime import date
from decimal import Decimal

import pytest

from carteira.adapters.connectors.base import RowError, parse_date, parse_decimal
from carteira.adapters.connectors.portfolio_sheet.tab import Cells


def test_date_objects_are_accepted_as_is() -> None:
    assert parse_date(date(2026, 1, 10)) == date(2026, 1, 10)


@pytest.mark.parametrize("raw", [True, "abc", "Infinity", "NaN"])
def test_invalid_numbers_are_rejected(raw: object) -> None:
    with pytest.raises(RowError):
        parse_decimal(raw, decimal_comma=True)


def test_numeric_cells_follow_the_same_limits_as_text() -> None:
    import pytest  # noqa: PLC0415

    from carteira.adapters.connectors.base import RowError, parse_decimal  # noqa: PLC0415

    for raw in (float("inf"), float("nan"), 10**30, 1e300):
        with pytest.raises(RowError):
            parse_decimal(raw, decimal_comma=True)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("10,53", "10.53"),
        ("1.234,56", "1234.56"),
        ("1.500", "1500"),
        ("1.234.567", "1234567"),
        ("0.500", "0.500"),  # meia cota, não quinhentas
        ("-0.125", "-0.125"),
        ("10.53", "10.53"),  # ponto digitado no lugar da vírgula: nunca 1053
        ("0.5", "0.5"),
        ("-1.234,50", "-1234.50"),
    ],
)
def test_brazilian_numbers_never_grow_a_hundred_times(raw: str, expected: str) -> None:
    assert parse_decimal(raw, decimal_comma=True) == Decimal(expected)


@pytest.mark.parametrize("raw", ["12.34,56", "1.23.45", "1.2.3", "1,2,3"])
def test_mixed_up_separators_are_refused(raw: str) -> None:
    with pytest.raises(RowError):
        parse_decimal(raw, decimal_comma=True)


def test_text_in_excel_with_a_lone_dot_group_asks_instead_of_guessing() -> None:
    cells = Cells(("1.500", "10.53", 1.5), {"quantidade": 0, "preco": 1, "custos": 2}, None)

    with pytest.raises(RowError, match="sem o ponto de milhar"):
        cells.decimal("quantidade")
    assert cells.decimal("preco") == Decimal("10.53")
    assert cells.decimal("custos") == Decimal("1.5")
