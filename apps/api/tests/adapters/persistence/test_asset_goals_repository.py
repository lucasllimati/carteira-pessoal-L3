import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetGoalRepository,
    LedgerRepository,
    TickerAliasRepository,
    UserRepository,
)
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration


def _user(session: Session, email: str) -> uuid.UUID:
    row = UserRepository(session).add(email, "hash")
    assert row is not None
    return row.id


def _main(session: Session, user_id: uuid.UUID) -> uuid.UUID:
    return PortfolioRepository(session).main(user_id).id


def _trade(ticker: str) -> Trade:
    return Trade(
        trade_date=date(2026, 1, 10),
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(10),
        unit_price=Money(Decimal(10), Currency.BRL),
        fees=Money.zero(Currency.BRL),
    )


def _set(repo: AssetGoalRepository, user_id: uuid.UUID, ticker: str, *steps: int) -> None:
    repo.replace(
        user_id, ticker, currency="BRL", kind="quantity", steps=[Decimal(s) for s in steps]
    )


def _goals(session: Session, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> dict[str, list[int]]:
    result: dict[str, list[int]] = {}
    for row in AssetGoalRepository(session, portfolio_id).list_rows(user_id):
        result.setdefault(row.ticker, []).append(int(row.target))
    return result


def test_replacing_swaps_every_step_and_empty_removes_them(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "metas@exemplo.com")
        main = _main(session, user_id)
        repo = AssetGoalRepository(session, main)
        _set(repo, user_id, "MXRF11", 100, 50)
        _set(repo, user_id, "ITSA4", 200)
        _set(repo, user_id, "MXRF11", 150, 300)
        first = _goals(session, user_id, main)

        _set(repo, user_id, "ITSA4")

        second = _goals(session, user_id, main)

    assert first == {"ITSA4": [200], "MXRF11": [150, 300]}
    assert second == {"MXRF11": [150, 300]}


def test_goals_of_one_person_or_portfolio_are_invisible_to_the_others(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        ana, bia = (_user(session, f"{n}-meta@exemplo.com") for n in ("ana", "bia"))
        main = _main(session, ana)
        second = PortfolioRepository(session).add(ana, "Carteira 2").id
        _set(AssetGoalRepository(session, main), ana, "MXRF11", 50)

        _set(AssetGoalRepository(session, second), ana, "MXRF11")
        _set(AssetGoalRepository(session, _main(session, bia)), bia, "MXRF11")

        mine = _goals(session, ana, main)
        elsewhere = _goals(session, ana, second)
        hers = list(AssetGoalRepository(session, main).list_rows(bia))

    assert mine == {"MXRF11": [50]}
    assert (elsewhere, hers) == ({}, [])


def test_goals_of_an_asset_that_left_the_history_go_with_it(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "orfa-meta@exemplo.com")
        main = _main(session, user_id)
        second = PortfolioRepository(session).add(user_id, "Carteira 2").id
        for portfolio_id, key in ((main, "a"), (second, "b")):
            LedgerRepository(session, portfolio_id).add_trade(user_id, _trade("MXRF11"), key)
            _set(AssetGoalRepository(session, portfolio_id), user_id, "MXRF11", 50, 100)
        ledger = LedgerRepository(session, second)
        ledger.delete_trade(user_id, ledger.list_trade_rows(user_id)[0].id)

        dropped = ledger.drop_orphan_asset_goals(user_id)
        left = [_goals(session, user_id, p) for p in (main, second)]

    assert dropped == ["MXRF11"]
    assert left == [{"MXRF11": [50, 100]}, {}]


def test_a_new_ticker_code_inherits_the_goals_unless_it_has_its_own(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "troca-meta@exemplo.com")
        main = _main(session, user_id)
        second = PortfolioRepository(session).add(user_id, "Carteira 2").id
        _set(AssetGoalRepository(session, main), user_id, "VELHO3", 10, 20)
        _set(AssetGoalRepository(session, second), user_id, "VELHO3", 30)
        _set(AssetGoalRepository(session, second), user_id, "NOVO3", 40)

        TickerAliasRepository(session).merge_settings(user_id, "VELHO3", "NOVO3")

        left = [_goals(session, user_id, p) for p in (main, second)]

    assert left == [{"NOVO3": [10, 20]}, {"NOVO3": [40]}]
