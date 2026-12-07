"""`list_ledger_of_tickers` e `tickers_of_import`: o ledger dos ativos tocados, sem reler
o resto, igual ao ledger inteiro filtrado e isolado por pessoa e carteira."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    CorporateEventRepository,
    LedgerRepository,
    UserRepository,
)
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration


def _user(session: Session, email: str) -> tuple[uuid.UUID, uuid.UUID]:
    row = UserRepository(session).add(email, "hash")
    assert row is not None
    return row.id, PortfolioRepository(session).main(row.id).id


def _buy(ticker: str, day: int) -> Trade:
    return Trade(
        trade_date=date(2026, 3, day),
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(10),
        unit_price=Money(Decimal("10"), Currency.BRL),
        fees=Money(Decimal(0), Currency.BRL),
    )


def _split(ticker: str, day: int) -> CorporateEvent:
    return CorporateEvent(
        event_date=date(2026, 3, day),
        ticker=ticker,
        kind=CorporateEventKind.SPLIT,
        quantity=Decimal(10),
        currency=Currency.BRL,
    )


def _fill(session: Session, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> uuid.UUID:
    ledger = LedgerRepository(session, portfolio_id)
    events = CorporateEventRepository(session, portfolio_id)
    row = ledger.add_import(
        user_id=user_id,
        source="csv",
        file_name="a.csv",
        file_sha256=uuid.uuid4().hex * 2,
        trades_read=2,
        trades_inserted=2,
    )
    ledger.add_trades(user_id, row.id, [(_buy("ITSA4", 2), "i1"), (_buy("WEGE3", 3), "w1")])
    ledger.add_trade(user_id, _buy("ITSA4", 5), "i2")
    ledger.add_trade(user_id, _buy("BBAS3", 4), "b1")
    events.add_events(user_id, row.id, [(_split("ITSA4", 6), "e1")])
    events.add_events(user_id, None, [(_split("BBAS3", 7), "e2")])
    return row.id


def test_the_ledger_of_some_tickers_is_the_whole_ledger_filtered_in_the_same_order(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id, main = _user(session, "ativos@exemplo.com")
        _fill(session, user_id, main)
        repo = LedgerRepository(session, main)

        whole = repo.list_ledger(user_id)
        some = repo.list_ledger_of_tickers(user_id, {"ITSA4", "BBAS3"})
        one = repo.list_ledger_of(user_id, "WEGE3")
        none = repo.list_ledger_of_tickers(user_id, set())

    assert some == [entry for entry in whole if entry.ticker in {"ITSA4", "BBAS3"}]
    assert one == [entry for entry in whole if entry.ticker == "WEGE3"]
    assert none == []


def test_the_ledger_of_tickers_reads_in_two_queries_whatever_the_number_of_tickers(
    engine: Engine, session_factory: sessionmaker[Session]
) -> None:
    statements: list[str] = []

    def count(*args: object) -> None:
        statements.append(str(args[2]))

    with session_factory.begin() as session:
        user_id, main = _user(session, "consultas@exemplo.com")
        _fill(session, user_id, main)
        repo = LedgerRepository(session, main)
        session.flush()  # nada pendente: só as leituras contam
        event.listen(engine, "before_cursor_execute", count)
        try:
            repo.list_ledger_of_tickers(user_id, {"ITSA4", "BBAS3", "WEGE3", "PETR4"})
        finally:
            event.remove(engine, "before_cursor_execute", count)

    assert len(statements) == 2
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in statements)


def test_other_people_and_portfolios_never_enter_the_ledger_of_tickers(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        ana, ana_main = _user(session, "ana@exemplo.com")
        bia, bia_main = _user(session, "bia@exemplo.com")
        second = PortfolioRepository(session).add(ana, "Carteira 2").id
        _fill(session, bia, bia_main)
        LedgerRepository(session, second).add_trade(ana, _buy("ITSA4", 9), "x")

        mine = LedgerRepository(session, ana_main).list_ledger_of_tickers(ana, {"ITSA4"})
        others = LedgerRepository(session, bia_main).list_ledger_of_tickers(ana, {"ITSA4"})

    assert mine == []
    assert others == []


def test_tickers_of_an_import_come_from_its_trades_and_events_only(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id, main = _user(session, "importacao@exemplo.com")
        import_id = _fill(session, user_id, main)
        bia, bia_main = _user(session, "bia2@exemplo.com")

        mine = LedgerRepository(session, main).tickers_of_import(user_id, import_id)
        not_mine = LedgerRepository(session, bia_main).tickers_of_import(bia, import_id)

    assert mine == {"ITSA4", "WEGE3"}
    assert not_mine == set()


def test_a_huge_list_of_tickers_goes_in_one_parameter(
    session_factory: sessionmaker[Session],
) -> None:
    """Acima dos 65.535 parâmetros de uma consulta: os códigos vão num array só."""
    many = {f"T{n:05d}" for n in range(70_000)}
    with session_factory.begin() as session:
        user_id, main = _user(session, "muitos@exemplo.com")
        _fill(session, user_id, main)

        entries = LedgerRepository(session, main).list_ledger_of_tickers(user_id, many | {"WEGE3"})

    assert [entry.ticker for entry in entries] == ["WEGE3"]
