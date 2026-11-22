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
    "tax_opening_losses",
    "user_totp",
    "user_recovery_codes",
    "login_challenges",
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


def test_trades_from_the_statement_are_marked_as_settlement_dates(
    migrations: Config, engine: Engine
) -> None:
    """0008: o que veio do extrato de Movimentação fica com a data da liquidação."""
    command.downgrade(migrations, "0007")
    with engine.begin() as connection:
        user_id = connection.scalar(
            text(
                "INSERT INTO users (id, email, password_hash) "
                "VALUES (gen_random_uuid(), 'liquidacao@exemplo.com', 'x') RETURNING id"
            )
        )
        for source in ("b3_movimentacao", "b3_negociacao"):
            import_id = connection.scalar(
                text(
                    "INSERT INTO imports (id, user_id, source, file_name, file_sha256, "
                    "trades_read, trades_inserted) VALUES (gen_random_uuid(), :user_id, "
                    ":source, 'x.xlsx', :sha, 1, 1) RETURNING id"
                ),
                {"user_id": user_id, "source": source, "sha": source.ljust(64, "0")},
            )
            connection.execute(
                text(
                    "INSERT INTO trades (id, user_id, import_id, trade_date, ticker, side, "
                    "quantity, unit_price, fees, currency, dedupe_key) VALUES "
                    "(gen_random_uuid(), :user_id, :import_id, '2026-03-03', 'ITSA4', 'buy', "
                    "1, 10, 0, 'BRL', :key)"
                ),
                {"user_id": user_id, "import_id": import_id, "key": source},
            )

    command.upgrade(migrations, "head")

    with engine.connect() as connection:
        flags = dict(
            connection.execute(text("SELECT dedupe_key, is_settlement_date FROM trades")).all()
        )
    assert flags == {"b3_movimentacao": True, "b3_negociacao": False}


def test_queries_have_a_statement_timeout(engine: Engine) -> None:
    with engine.connect() as connection:
        assert connection.scalar(text("SHOW statement_timeout")) == "15s"
