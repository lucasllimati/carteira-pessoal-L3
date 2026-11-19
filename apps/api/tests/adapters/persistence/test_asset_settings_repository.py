import uuid
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.repositories import AssetSettingsRepository, UserRepository

pytestmark = pytest.mark.integration


def _user(session: Session, email: str) -> uuid.UUID:
    row = UserRepository(session).add(email, "hash")
    assert row is not None
    return row.id


def _rows(
    session: Session, user_id: uuid.UUID
) -> dict[str, tuple[Decimal | None, str | None, Decimal | None]]:
    return {
        row.ticker: (row.ceiling_price, row.target_class, row.target_pct)
        for row in AssetSettingsRepository(session).list_rows(user_id)
    }


def test_ceiling_and_target_live_in_the_same_row(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id = _user(session, "teto@exemplo.com")
        repo = AssetSettingsRepository(session)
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
        repo = AssetSettingsRepository(session)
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
        repo = AssetSettingsRepository(session)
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
        repo = AssetSettingsRepository(session)
        repo.set_ceiling(owner, "ITSA4", "BRL", Decimal(12))
        repo.replace_targets(
            owner, currency="BRL", asset_class="acoes", targets={"ITSA4": Decimal(100)}
        )

        repo.clear_ceiling(other, "ITSA4")
        repo.replace_targets(other, currency="BRL", asset_class="acoes", targets={})

        assert _rows(session, other) == {}
        assert _rows(session, owner) == {
            "ITSA4": (Decimal("12.00000000"), "acoes", Decimal("100.00"))
        }
