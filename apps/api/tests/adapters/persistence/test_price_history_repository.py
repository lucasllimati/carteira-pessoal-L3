from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.repositories import PriceHistoryRepository
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

BRL, USD = Currency.BRL, Currency.USD


def test_saved_closes_are_read_back_by_range_and_never_overwritten(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        repo = PriceHistoryRepository(session)
        repo.save(
            "ITSA4", BRL, {date(2026, 1, 5): Decimal("10.5")}, (date(2026, 1, 1), date(2026, 1, 5))
        )
        repo.save(
            "ITSA4", BRL, {date(2026, 1, 5): Decimal(99)}, (date(2026, 1, 5), date(2026, 1, 5))
        )
        repo.save(
            "ITSA4", USD, {date(2026, 1, 6): Decimal(2)}, (date(2026, 1, 6), date(2026, 1, 6))
        )

        closes = repo.closes_on(
            [("ITSA4", BRL), ("VALE3", BRL)], [date(2026, 1, 5), date(2026, 1, 6)]
        )

    assert closes == {"ITSA4": {date(2026, 1, 5): Decimal("10.5")}, "VALE3": {}}


def test_coverage_grows_on_both_ends(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        repo = PriceHistoryRepository(session)
        repo.save("ITSA4", BRL, {}, (date(2026, 2, 1), date(2026, 2, 28)))
        repo.save("ITSA4", BRL, {}, (date(2026, 1, 1), date(2026, 1, 31)))
        repo.save("ITSA4", BRL, {}, (date(2026, 3, 1), date(2026, 3, 9)))

        covered = repo.coverages([("ITSA4", BRL), ("ITSA4", USD)])

    assert covered == {("ITSA4", BRL): (date(2026, 1, 1), date(2026, 3, 9))}


def test_saving_without_coverage_keeps_the_interval_untouched(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        repo = PriceHistoryRepository(session)
        repo.save("ITSA4", BRL, {date(2026, 1, 5): Decimal(10)}, None)

        assert repo.coverages([("ITSA4", BRL)]) == {}
        assert repo.closes_on([("ITSA4", BRL)], [date(2026, 1, 5)]) == {
            "ITSA4": {date(2026, 1, 5): Decimal(10)}
        }
