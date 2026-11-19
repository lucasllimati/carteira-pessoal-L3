import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect, text

from carteira.adapters.persistence import models  # noqa: F401 - registra as tabelas
from carteira.adapters.persistence.db import Base

pytestmark = pytest.mark.integration

TABLES = {
    "users",
    "sessions",
    "imports",
    "trades",
    "user_asset_classes",
    "allocation_targets",
    "income_events",
    "audit_events",
    "corporate_events",
    "holdings",
    "holding_entries",
    "reserve_goals",
    "index_rates",
    "user_asset_settings",
    "price_history",
    "price_coverage",
    "watchlist_items",
}


def test_migrations_upgrade_downgrade_and_upgrade_again(migrations: Config, engine: Engine) -> None:
    command.downgrade(migrations, "base")
    assert TABLES.isdisjoint(inspect(engine).get_table_names())

    command.upgrade(migrations, "head")
    assert set(inspect(engine).get_table_names()) >= TABLES


def test_migrations_match_the_models(engine: Engine) -> None:
    with engine.connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)

    assert diff == []


def test_new_asset_classes_are_accepted_after_the_upgrade(engine: Engine) -> None:
    with engine.begin() as connection:
        user_id = connection.scalar(
            text(
                "INSERT INTO users (id, email, password_hash) "
                "VALUES (gen_random_uuid(), 'classes@exemplo.com', 'x') RETURNING id"
            )
        )
        connection.execute(
            text(
                "INSERT INTO allocation_targets (user_id, currency, asset_class, target_pct) "
                "VALUES (:user_id, 'BRL', 'renda_fixa', 100)"
            ),
            {"user_id": user_id},
        )
