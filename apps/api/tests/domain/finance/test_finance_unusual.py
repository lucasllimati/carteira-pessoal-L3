"""Gasto fora do padrão da categoria."""

from decimal import Decimal

import pytest

from carteira.domain.finance.unusual import usual_when_unusual

USUAL = [Decimal(v) for v in ("80", "100", "90", "120", "5000")]


@pytest.mark.parametrize(
    ("amount", "expected"),
    [("300", Decimal("100.00")), ("299.99", None), ("100", None)],
)
def test_three_times_the_middle_value_is_unusual(amount: str, expected: Decimal | None) -> None:
    # O gasto antigo de 5.000 não puxa a referência: o valor do meio continua 100.
    assert usual_when_unusual(Decimal(amount), USUAL) == expected


def test_small_amounts_and_short_history_do_not_warn() -> None:
    assert usual_when_unusual(Decimal(50), [Decimal(5)] * 9) is None
    assert usual_when_unusual(Decimal(105), [Decimal(5)] * 9) == Decimal("5.00")
    assert usual_when_unusual(Decimal(9000), USUAL[:4]) is None
