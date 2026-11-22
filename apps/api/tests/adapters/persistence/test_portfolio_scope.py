"""Repositórios amarrados à carteira (ADR 0009) e o repositório das carteiras."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetSettingsRepository,
    LedgerRepository,
    UserRepository,
)
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration


def _user(session: Session, email: str) -> uuid.UUID:
    row = UserRepository(session).add(email, "hash")
    assert row is not None
    return row.id


def _trade(ticker: str) -> Trade:
    price = Money(Decimal("10"), Currency.BRL)
    return Trade(
        trade_date=date(2026, 3, 3),
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(1),
        unit_price=price,
        fees=Money(Decimal(0), Currency.BRL),
    )


def test_a_new_person_starts_with_the_main_portfolio(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "principal@exemplo.com")

        rows = PortfolioRepository(session).list_rows(user_id)

    assert [(row.name, row.is_main) for row in rows] == [("Carteira principal", True)]


def test_rows_of_one_portfolio_are_invisible_from_another(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "escopo@exemplo.com")
        portfolios = PortfolioRepository(session)
        main = portfolios.main(user_id).id
        second = portfolios.add(user_id, "Carteira 2").id
        LedgerRepository(session, main).add_trade(user_id, _trade("ITSA4"), "a")
        LedgerRepository(session, second).add_trade(user_id, _trade("WEGE3"), "b")

        in_main = [t.ticker for t in LedgerRepository(session, main).list_trades(user_id)]
        in_second = [t.ticker for t in LedgerRepository(session, second).list_trades(user_id)]
        everywhere = sorted(t.ticker for t in LedgerRepository(session, None).list_trades(user_id))

    assert in_main == ["ITSA4"]
    assert in_second == ["WEGE3"]
    assert everywhere == ["ITSA4", "WEGE3"]


def test_the_same_dedupe_key_fits_in_two_portfolios(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "mesma-chave@exemplo.com")
        portfolios = PortfolioRepository(session)
        targets = [portfolios.main(user_id).id, portfolios.add(user_id, "Carteira 2").id]

        inserted = [
            LedgerRepository(session, target).add_trades(user_id, None, [(_trade("ITSA4"), "k")])
            for target in targets
        ]

    assert inserted == [1, 1]


def test_writing_without_a_portfolio_is_refused(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "sem-carteira@exemplo.com")

        with pytest.raises(ValueError, match="portfolio"):
            LedgerRepository(session, None).add_trade(user_id, _trade("ITSA4"), "k")


def test_make_main_moves_the_flag(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "troca@exemplo.com")
        portfolios = PortfolioRepository(session)
        second = portfolios.add(user_id, "Carteira 2").id

        moved = portfolios.make_main(user_id, second)
        mains = [row.id for row in portfolios.list_rows(user_id) if row.is_main]

    assert moved is True
    assert mains == [second]


def test_the_main_portfolio_cannot_be_deleted(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "nao-apaga@exemplo.com")
        portfolios = PortfolioRepository(session)

        deleted = portfolios.delete(user_id, portfolios.main(user_id).id)

    assert deleted is False


def test_another_persons_portfolio_is_not_found(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        ana = _user(session, "ana-carteira@exemplo.com")
        bia = _user(session, "bia-carteira@exemplo.com")
        portfolios = PortfolioRepository(session)
        ana_main = portfolios.main(ana).id

        assert portfolios.get(bia, ana_main) is None
        assert portfolios.rename(bia, ana_main, "Minha") is False
        assert portfolios.make_main(bia, ana_main) is False
        assert portfolios.delete(bia, portfolios.add(ana, "Outra").id) is False


def test_asset_counts_per_portfolio(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "contagem@exemplo.com")
        portfolios = PortfolioRepository(session)
        main = portfolios.main(user_id).id
        second = portfolios.add(user_id, "Carteira 2").id
        ledger = LedgerRepository(session, main)
        ledger.add_trade(user_id, _trade("ITSA4"), "a")
        ledger.add_trade(user_id, _trade("ITSA4"), "b")
        ledger.add_trade(user_id, _trade("WEGE3"), "c")

        counts = portfolios.asset_counts(user_id)

    assert counts == {main: 2, second: 0}


def test_make_main_works_whatever_the_order_of_the_rows(
    session_factory: sessionmaker[Session],
) -> None:
    """Índice único parcial não é adiável: o Postgres confere linha a linha no UPDATE.

    Voltar a principal para a carteira original (fisicamente antes da atual) ligaria a
    nova antes de desligar a antiga num UPDATE único: duas principais por um instante e
    `duplicate key`. Por isso a troca desliga primeiro e liga depois.
    """
    with session_factory.begin() as session:
        user_id = _user(session, "ordem@exemplo.com")
        portfolios = PortfolioRepository(session)
        original = portfolios.main(user_id).id
        second = portfolios.add(user_id, "Carteira 2").id

        there = portfolios.make_main(user_id, second)
        back = portfolios.make_main(user_id, original)
        mains = [row.id for row in portfolios.list_rows(user_id) if row.is_main]

    assert (there, back) == (True, True)
    assert mains == [original]


def test_limits_count_the_whole_person_not_one_portfolio(
    session_factory: sessionmaker[Session],
) -> None:
    """Os tetos (50 mil lançamentos etc.) valem por pessoa, somando as carteiras: mais
    carteiras não multiplicam o espaço (nem o tamanho da exportação)."""
    with session_factory.begin() as session:
        user_id = _user(session, "teto@exemplo.com")
        portfolios = PortfolioRepository(session)
        main = portfolios.main(user_id).id
        second = portfolios.add(user_id, "Carteira 2").id
        LedgerRepository(session, main).add_trade(user_id, _trade("ITSA4"), "a")
        LedgerRepository(session, second).add_trade(user_id, _trade("WEGE3"), "b")

        counted = [LedgerRepository(session, p).count_trades(user_id) for p in (main, second)]

    assert counted == [2, 2]


def test_orphan_cleanup_in_one_portfolio_keeps_the_ceiling_of_another(
    session_factory: sessionmaker[Session],
) -> None:
    """O último negócio de ITSA4 sai da Carteira 2: só o teto dela some; o da principal fica."""
    with session_factory.begin() as session:
        user_id = _user(session, "orfao-carteiras@exemplo.com")
        portfolios = PortfolioRepository(session)
        main = portfolios.main(user_id).id
        second = portfolios.add(user_id, "Carteira 2").id
        for portfolio_id, key in ((main, "a"), (second, "b")):
            LedgerRepository(session, portfolio_id).add_trade(user_id, _trade("ITSA4"), key)
            AssetSettingsRepository(session, portfolio_id).set_ceiling(
                user_id, "ITSA4", "BRL", Decimal(12)
            )
        ledger = LedgerRepository(session, second)
        trade_id = ledger.list_trade_rows(user_id)[0].id
        ledger.delete_trade(user_id, trade_id)

        dropped = ledger.drop_orphan_asset_settings(user_id)
        left = {
            p: [r.ticker for r in AssetSettingsRepository(session, p).list_rows(user_id)]
            for p in (main, second)
        }

    assert dropped == ["ITSA4"]
    assert left == {main: ["ITSA4"], second: []}
