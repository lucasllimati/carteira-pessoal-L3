from datetime import date

import pytest

from carteira.adapters.connectors.base import RowError, parse_date, parse_decimal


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
