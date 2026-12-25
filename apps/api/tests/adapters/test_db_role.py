"""O papel de execução (R5) lê e grava linhas, e nada além disso."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, make_url, text
from sqlalchemy.exc import ProgrammingError

from carteira.adapters.persistence.db import make_engine
from carteira.adapters.persistence.db_role import ensure_app_role

ROLE = "carteira_app"


@pytest.fixture
def limited(engine: Engine, database_url: str) -> Iterator[Engine]:
    ensure_app_role(engine, role=ROLE, password="primeira senha")
    ensure_app_role(engine, role=ROLE, password="senha 'nova'")  # repetir troca a senha
    app = make_engine(make_url(database_url).set(username=ROLE, password="senha 'nova'"))
    yield app
    app.dispose()
    with engine.begin() as connection:
        connection.execute(text(f"DROP OWNED BY {ROLE}"))
        connection.execute(text(f"DROP ROLE {ROLE}"))


def test_reads_and_writes_rows(limited: Engine) -> None:
    with limited.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO users (id, email, password_hash) "
                "VALUES (gen_random_uuid(), 'ana@example.com', 'x')"
            )
        )
        assert connection.scalar(text("SELECT count(*) FROM users")) == 1
        connection.execute(text("DELETE FROM users"))


@pytest.mark.parametrize(
    "statement",
    [
        "CREATE TABLE invasor (id int)",
        "DROP TABLE users",
        "TRUNCATE users CASCADE",
        "ALTER TABLE users ADD COLUMN x int",
        "UPDATE alembic_version SET version_num = 'x'",
        "CREATE ROLE outro SUPERUSER",
        "SELECT pg_read_file('/etc/passwd')",
        "COPY users TO PROGRAM 'cat'",
    ],
)
def test_cannot_go_beyond_rows(limited: Engine, statement: str) -> None:
    refused = pytest.raises(ProgrammingError, match=r"permission denied|must be owner")
    with refused, limited.begin() as connection:
        connection.execute(text(statement))


def test_tables_from_later_migrations_are_reachable(engine: Engine, limited: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE futura (id int)"))
    try:
        with limited.begin() as connection:
            connection.execute(text("INSERT INTO futura VALUES (1)"))
    finally:
        with engine.begin() as connection:
            connection.execute(text("DROP TABLE futura"))
