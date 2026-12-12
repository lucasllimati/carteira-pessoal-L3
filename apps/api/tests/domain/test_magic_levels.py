"""Níveis do número mágico: quantas cotas por mês o rendimento já compra e o próximo degrau."""

from decimal import Decimal

import pytest

from carteira.domain.portfolio.magic import magic_level, next_level, next_round_level


@pytest.mark.parametrize(
    ("quantity", "magic", "expected"),
    [
        ("856", 124, 6),  # 6,9 vezes o número mágico: compra 6 cotas por mês
        ("868", 124, 7),
        ("47", 95, 0),
        ("0", 95, 0),
        ("124.5", 124, 1),
    ],
)
def test_the_level_is_how_many_magic_numbers_you_hold(
    quantity: str, magic: int, expected: int
) -> None:
    assert magic_level(Decimal(quantity), magic) == expected


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (0, 1),
        (1, 2),
        (6, 7),
        (9, 10),
        (10, 15),
        (15, 20),
        (20, 25),
        (25, 50),
        (50, 100),
        (60, 100),
        (100, 150),
        (150, 200),
        (230, 250),
        (250, 300),
    ],
)
def test_the_next_level_goes_one_by_one_up_to_ten_then_round(level: int, expected: int) -> None:
    assert next_level(level) == expected


@pytest.mark.parametrize(
    ("level", "expected"),
    [
        (0, 1),
        (4, 5),
        (5, 10),
        (6, 10),
        (9, 10),
        (10, 15),
        (25, 50),
        (100, 150),
        (260, 300),
    ],
)
def test_the_next_round_level_skips_six_to_nine(level: int, expected: int) -> None:
    assert next_round_level(level) == expected


def test_a_negative_level_is_a_bug() -> None:
    with pytest.raises(ValueError, match="nível"):
        next_level(-1)
