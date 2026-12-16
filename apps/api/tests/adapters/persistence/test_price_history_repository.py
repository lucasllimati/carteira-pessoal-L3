from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import OperationalError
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

        closes = repo.closes_between(
            [("ITSA4", BRL), ("VALE3", BRL)], date(2026, 1, 5), date(2026, 1, 6)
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
        assert repo.closes_between([("ITSA4", BRL)], date(2026, 1, 5), date(2026, 1, 5)) == {
            "ITSA4": {date(2026, 1, 5): Decimal(10)}
        }


def save_days(session: Session, ticker: str, closes: dict[date, str]) -> None:
    PriceHistoryRepository(session).save(
        ticker, BRL, {day: Decimal(value) for day, value in closes.items()}, None
    )


def test_closes_between_reads_one_range_per_asset(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        save_days(
            session,
            "ITSA4",
            {date(2026, 1, 2): "10", date(2026, 1, 5): "11", date(2026, 2, 2): "12"},
        )
        save_days(session, "VALE3", {date(2026, 1, 5): "60"})

        closes = PriceHistoryRepository(session).closes_between(
            [("ITSA4", BRL), ("VALE3", BRL), ("PETR4", BRL)], date(2026, 1, 3), date(2026, 1, 31)
        )

    assert closes == {
        "ITSA4": {date(2026, 1, 5): Decimal(11)},
        "VALE3": {date(2026, 1, 5): Decimal(60)},
        "PETR4": {},
    }


def test_last_close_at_each_point_reads_at_most_one_row_per_point(
    session_factory: sessionmaker[Session],
) -> None:
    """Parte semanal da série: o último fechamento até cada sexta, de no máximo 10 dias
    antes (nunca o histórico inteiro do ativo)."""
    with session_factory.begin() as session:
        save_days(
            session,
            "ITSA4",
            {
                date(2020, 1, 6): "8",
                date(2020, 1, 8): "9",  # último até a sexta 10/01
                date(2020, 1, 13): "10",
                date(2020, 1, 15): "11",  # último até a sexta 17/01
                date(2020, 3, 2): "12",  # longe demais da sexta 07/02
            },
        )

        closes = PriceHistoryRepository(session).last_closes_at(
            [("ITSA4", BRL), ("VALE3", BRL)],
            [date(2020, 1, 10), date(2020, 1, 17), date(2020, 2, 7)],
            max_stale_days=10,
        )

    assert closes == {
        "ITSA4": {date(2020, 1, 8): Decimal(9), date(2020, 1, 15): Decimal(11)},
        "VALE3": {},
    }


def test_last_close_before_answers_only_the_asked_pairs(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as session:
        save_days(session, "ITSA4", {date(2012, 1, 5): "8", date(2012, 1, 6): "9"})
        save_days(session, "VALE3", {date(2012, 1, 6): "40"})

        closes = PriceHistoryRepository(session).last_close_before(
            [
                ("ITSA4", BRL, date(2012, 1, 6)),  # o próprio dia
                ("ITSA4", BRL, date(2012, 1, 8)),  # domingo: o da sexta
                ("ITSA4", BRL, date(2012, 2, 8)),  # longe demais
                ("VALE3", BRL, date(2012, 1, 5)),  # só há fechamento depois
            ],
            max_stale_days=10,
        )

    assert closes == {"ITSA4": {date(2012, 1, 6): Decimal(9), date(2012, 1, 8): Decimal(9)}}


def test_with_a_writer_the_cache_is_committed_on_its_own(
    session_factory: sessionmaker[Session],
) -> None:
    """DE-4: o cache global não fica na transação da pessoa (nem trava outra pessoa no
    `ON CONFLICT` até o pedido acabar, nem some se o pedido der erro depois)."""
    day = date(2026, 1, 5)
    with session_factory() as session:
        repo = PriceHistoryRepository(session, writer=session_factory)
        repo.save("ITSA4", BRL, {day: Decimal(10)}, (day, day))
        session.rollback()

    with session_factory() as other:
        reader = PriceHistoryRepository(other)
        assert reader.coverages([("ITSA4", BRL)]) == {("ITSA4", BRL): (day, day)}
        assert reader.closes_between([("ITSA4", BRL)], day, day) == {"ITSA4": {day: Decimal(10)}}


def test_a_failed_cache_write_is_skipped_and_logged(
    session_factory: sessionmaker[Session], caplog: pytest.LogCaptureFixture
) -> None:
    def broken() -> Session:
        raise OperationalError("connect", {}, Exception("pool timeout"))

    day = date(2026, 1, 5)
    with session_factory() as session:
        repo = PriceHistoryRepository(session, writer=broken)  # type: ignore[arg-type]
        repo.save("ITSA4", BRL, {day: Decimal(10)}, (day, day))

        assert repo.coverages([("ITSA4", BRL)]) == {}
    assert "price cache write skipped" in caplog.text
    assert "ITSA4" not in caplog.text
