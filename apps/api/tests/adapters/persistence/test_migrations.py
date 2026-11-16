import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect

pytestmark = pytest.mark.integration

TABLES = {"users", "sessions", "imports", "trades"}


def test_migrations_upgrade_downgrade_and_upgrade_again(migrations: Config, engine: Engine) -> None:
    command.downgrade(migrations, "base")
    assert TABLES.isdisjoint(inspect(engine).get_table_names())

    command.upgrade(migrations, "head")
    assert set(inspect(engine).get_table_names()) >= TABLES
