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


def _main(session: Session, user_id: uuid.UUID) -> uuid.UUID:
    return PortfolioRepository(session).main(user_id).id


def _rows(
    session: Session, user_id: uuid.UUID
) -> dict[str, tuple[Decimal | None, str | None, Decimal | None]]:
    return {
        row.ticker: (row.ceiling_price, row.target_class, row.target_pct)
        for row in AssetSettingsRepository(session, _main(session, user_id)).list_rows(user_id)
    }


def test_ceiling_and_target_live_in_the_same_row(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "teto@exemplo.com")
        repo = AssetSettingsRepository(session, _main(session, user_id))
        repo.set_ceiling(user_id, "ITSA4", "BRL", Decimal("12.5"))
        repo.replace_targets(
            user_id,
            currency="BRL",
            asset_class="acoes",
            targets={"ITSA4": Decimal(60), "BBAS3": Decimal(40)},
        )

        rows = _rows(session, user_id)

    assert rows == {
        "BBAS3": (None, "acoes", Decimal("40.00")),
        "ITSA4": (Decimal("12.50000000"), "acoes", Decimal("60.00")),
    }


def test_clearing_the_ceiling_keeps_the_target_and_drops_empty_rows(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "limpa@exemplo.com")
        repo = AssetSettingsRepository(session, _main(session, user_id))
        repo.set_ceiling(user_id, "ITSA4", "BRL", Decimal(12))
        repo.set_ceiling(user_id, "BBAS3", "BRL", Decimal(30))
        repo.replace_targets(
            user_id, currency="BRL", asset_class="acoes", targets={"ITSA4": Decimal(100)}
        )

        repo.clear_ceiling(user_id, "ITSA4")
        repo.clear_ceiling(user_id, "BBAS3")

        rows = _rows(session, user_id)

    assert rows == {"ITSA4": (None, "acoes", Decimal("100.00"))}


def test_replacing_targets_touches_only_that_class_and_currency(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "metas@exemplo.com")
        repo = AssetSettingsRepository(session, _main(session, user_id))
        repo.replace_targets(
            user_id, currency="BRL", asset_class="acoes", targets={"ITSA4": Decimal(100)}
        )
        repo.replace_targets(
            user_id, currency="BRL", asset_class="fiis", targets={"MXRF11": Decimal(100)}
        )
        repo.set_ceiling(user_id, "ITSA4", "BRL", Decimal(12))

        repo.replace_targets(user_id, currency="BRL", asset_class="acoes", targets={})

        rows = _rows(session, user_id)

    assert rows == {
        "ITSA4": (Decimal("12.00000000"), None, None),
        "MXRF11": (None, "fiis", Decimal("100.00")),
    }


def test_settings_are_isolated_by_user(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        owner = _user(session, "dono@exemplo.com")
        other = _user(session, "outro@exemplo.com")
        repo = AssetSettingsRepository(session, _main(session, owner))
        repo.set_ceiling(owner, "ITSA4", "BRL", Decimal(12))
        repo.replace_targets(
            owner, currency="BRL", asset_class="acoes", targets={"ITSA4": Decimal(100)}
        )

        theirs = AssetSettingsRepository(session, _main(session, other))
        theirs.clear_ceiling(other, "ITSA4")
        theirs.replace_targets(other, currency="BRL", asset_class="acoes", targets={})
        # Repositório da carteira do dono com o id de outra pessoa: não acha nada.
        repo.clear_ceiling(other, "ITSA4")

        assert _rows(session, other) == {}
        assert _rows(session, owner) == {
            "ITSA4": (Decimal("12.00000000"), "acoes", Decimal("100.00"))
        }


def _buy(ledger: LedgerRepository, user_id: uuid.UUID, ticker: str) -> None:
    trade = Trade(
        trade_date=date(2026, 1, 10),
        ticker=ticker,
        side=TradeSide.BUY,
        quantity=Decimal(10),
        unit_price=Money(Decimal(10), Currency.BRL),
        fees=Money(Decimal(0), Currency.BRL),
    )
    ledger.add_trade(user_id, trade, f"{user_id}-{ticker}")


def test_orphan_cleanup_drops_only_assets_without_history_of_that_user(
    session_factory: sessionmaker[Session],
) -> None:
    """Ana tem só ITSA4; Bia tem VALE3. Os dois têm teto nos dois ativos."""
    with session_factory.begin() as session:
        ana = _user(session, "ana-orfao@exemplo.com")
        bia = _user(session, "bia-orfao@exemplo.com")
        ledger = LedgerRepository(session, _main(session, ana))
        _buy(ledger, ana, "ITSA4")
        _buy(LedgerRepository(session, _main(session, bia)), bia, "VALE3")
        for user_id in (ana, bia):
            repo = AssetSettingsRepository(session, _main(session, user_id))
            repo.set_ceiling(user_id, "ITSA4", "BRL", Decimal(12))
            repo.set_ceiling(user_id, "VALE3", "BRL", Decimal(60))

        dropped = ledger.drop_orphan_asset_settings(ana)

        assert dropped == ["VALE3"]
        assert set(_rows(session, ana)) == {"ITSA4"}
        assert set(_rows(session, bia)) == {"ITSA4", "VALE3"}
