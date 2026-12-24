"""Vacância ponderada pela área e o corte do número duvidoso."""

from datetime import date
from decimal import Decimal

from carteira.domain.portfolio.fund_report import Building, weighted_vacancy

DAY = date(2026, 9, 30)


def building(area: str, vacancy: str | None) -> Building:
    return Building(Decimal(area), None if vacancy is None else Decimal(vacancy))


def test_big_buildings_weigh_more() -> None:
    found = weighted_vacancy(DAY, [building("900", "0"), building("100", "0.5")])

    assert found is not None
    assert (found.percent, found.buildings, found.doubtful) == (Decimal("5.00"), 2, False)


def test_the_occupancy_typed_as_vacancy_is_doubtful() -> None:
    found = weighted_vacancy(DAY, [building("100", "1"), building("100", "0.9")])

    assert found is not None
    assert found.percent == Decimal("95.00")
    assert found.doubtful
    half = weighted_vacancy(DAY, [building("100", "0.5")])
    assert half is not None
    assert not half.doubtful


def test_no_area_no_building_or_a_gap_is_unknown() -> None:
    assert weighted_vacancy(DAY, []) is None
    assert weighted_vacancy(DAY, [building("0", "0")]) is None
    assert weighted_vacancy(DAY, [building("10", "0"), building("10", None)]) is None
