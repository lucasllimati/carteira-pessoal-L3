"""Gravação e retenção na pasta (só sistema de arquivos) e, com Docker, dump, conferência
num container descartável e restauração (PostgreSQL real)."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from carteira.adapters import postgres_backup
from carteira.adapters.persistence.repositories import PriceHistoryRepository, UserRepository
from carteira.core.backup import BackupError, backup_name
from carteira.domain.money import Currency

NOW = datetime(2026, 11, 23, 6, 0, tzinfo=UTC)


def container_id(container: PostgresContainer) -> str:
    return str(container.get_wrapped_container().id)


# --- pasta: sem Docker -----------------------------------------------------------------


def test_write_never_leaves_a_half_file_and_cleans_old_partials(tmp_path: Path) -> None:
    stale = tmp_path / "carteira-20261101T060000Z.dump.age.parcial"
    stale.write_bytes(b"sobra de uma falha")

    written = postgres_backup.write(tmp_path, b"cifrado", now=NOW)

    assert written.name == backup_name(NOW)
    assert written.read_bytes() == b"cifrado"
    assert sorted(p.name for p in tmp_path.iterdir()) == [backup_name(NOW)]


def test_prune_keeps_the_retention_and_never_touches_other_files(tmp_path: Path) -> None:
    for day in range(40):
        (tmp_path / backup_name(NOW - timedelta(days=day))).write_bytes(b"x")
    (tmp_path / "notas.txt").write_text("minhas notas", encoding="utf-8")
    (tmp_path / "carteira-20261399T000000Z.dump.age").write_bytes(b"nome com data invalida")

    pruned = postgres_backup.prune(tmp_path, now=NOW, keep=tmp_path / backup_name(NOW))

    left = {path.name for path in tmp_path.iterdir()}
    assert {"notas.txt", "carteira-20261399T000000Z.dump.age", backup_name(NOW)} <= left
    assert len(pruned.removed) + len(left) - 2 == 40
    assert len(left) - 2 <= 7 + 4 + 12


def test_prune_never_removes_the_new_backup_even_with_future_files(tmp_path: Path) -> None:
    """Doze arquivos com data no futuro não apagam os backups reais nem o recém-gravado."""
    for month in range(1, 13):
        (tmp_path / f"carteira-2099{month:02d}01T000000Z.dump.age").write_bytes(b"x")
    new = tmp_path / backup_name(NOW)
    new.write_bytes(b"novo")

    pruned = postgres_backup.prune(tmp_path, now=NOW, keep=new)

    assert new.exists()
    assert pruned.removed == []
    assert len(pruned.future) == 12


def test_prune_skips_folders_with_a_backup_name(tmp_path: Path) -> None:
    (tmp_path / backup_name(NOW - timedelta(days=500))).mkdir()

    pruned = postgres_backup.prune(tmp_path, now=NOW, keep=tmp_path / backup_name(NOW))

    assert pruned.removed == []


@pytest.mark.parametrize(
    ("user", "database", "container"),
    [("--file=x", "carteira", "abc"), ("carteira", "-c", "abc"), ("carteira", "db", "--rm")],
)
def test_arguments_that_look_like_options_are_refused(
    user: str, database: str, container: str
) -> None:
    with pytest.raises(BackupError, match="inválido"):
        postgres_backup.dump(container, user=user, database=database)


# --- PostgreSQL real -------------------------------------------------------------------


@pytest.mark.integration
def test_dump_check_and_restore_round_trip(
    postgres_container: PostgresContainer, session_factory: sessionmaker[Session]
) -> None:
    with session_factory.begin() as session:
        UserRepository(session).add("ana@example.com", "hash-qualquer")

    data = postgres_backup.dump(
        container_id(postgres_container),
        user=postgres_container.username,
        database=postgres_container.dbname,
    )
    check = postgres_backup.restore_check(data)

    assert data.startswith(b"PGDMP")
    assert (check.counts["users"], check.counts["portfolios"]) == (1, 1)
    assert check.migration


@pytest.mark.integration
def test_the_dump_leaves_out_the_public_price_cache(
    postgres_container: PostgresContainer, session_factory: sessionmaker[Session]
) -> None:
    """DE-13: fechamentos públicos e a cobertura deles ficam fora (as tabelas, vazias,
    ficam). Sem a cobertura junto, o restaurado acharia que já tem a série e nunca a
    buscaria de novo."""
    day = date(2026, 3, 2)
    with session_factory.begin() as session:
        UserRepository(session).add("cache@example.com", "hash-qualquer")
        PriceHistoryRepository(session).save("ITSA4", Currency.BRL, {day: Decimal(10)}, (day, day))

    data = postgres_backup.dump(
        container_id(postgres_container),
        user=postgres_container.username,
        database=postgres_container.dbname,
    )
    check = postgres_backup.restore_check(data)

    assert (check.counts["price_history"], check.counts["price_coverage"]) == (0, 0)
    assert check.counts["users"] >= 1


@pytest.mark.integration
@pytest.mark.usefixtures("database_url")  # as migrações criam as tabelas
def test_restore_refuses_a_database_with_tables(postgres_container: PostgresContainer) -> None:
    with pytest.raises(BackupError, match="banco vazio"):
        postgres_backup.restore(
            container_id(postgres_container),
            user=postgres_container.username,
            database=postgres_container.dbname,
            data=b"PGDMP",
        )


@pytest.mark.integration
def test_a_broken_dump_fails_the_check_and_leaves_no_container(database_url: str) -> None:
    with pytest.raises(BackupError, match="pg_restore"):
        postgres_backup.restore_check(b"PGDMP lixo")


@pytest.mark.parametrize(
    ("names", "row", "expected"),
    [
        (b"users\ntrades\n", b"", {}),  # backup de antes de Finanças
        (
            b"financial_goals\nfinance_accounts\n",
            b"2|1\n",
            {"finance_accounts": 2, "financial_goals": 1},
        ),
    ],
)
def test_only_the_tables_the_backup_has_are_counted(
    monkeypatch: pytest.MonkeyPatch, names: bytes, row: bytes, expected: dict[str, int]
) -> None:
    from carteira.adapters import postgres_backup as backup  # noqa: PLC0415

    answers = iter([names, row])
    monkeypatch.setattr(backup, "_run", lambda *_args, **_kwargs: next(answers))

    assert backup._count_later(["psql"]) == expected


def _psql(container: PostgresContainer, database: str, sql: str) -> str:
    result = container.exec(["psql", "-U", container.username, "-d", database, "-tA", "-c", sql])
    assert result.exit_code == 0, result.output
    return str(result.output.decode().strip())


@pytest.mark.integration
def test_restore_into_an_empty_database_is_all_or_nothing(
    postgres_container: PostgresContainer, session_factory: sessionmaker[Session]
) -> None:
    with session_factory.begin() as session:
        UserRepository(session).add("ana@example.com", "hash-qualquer")
    who = {
        "container": container_id(postgres_container),
        "user": postgres_container.username,
    }
    data = postgres_backup.dump(**who, database=postgres_container.dbname)
    _psql(postgres_container, postgres_container.dbname, "CREATE DATABASE restaurado")

    postgres_backup.restore(**who, database="restaurado", data=data)

    assert _psql(postgres_container, "restaurado", "SELECT count(*) FROM users") == "1"

    _psql(postgres_container, postgres_container.dbname, "CREATE DATABASE quebrado")
    broken = data[: len(data) // 2]
    with pytest.raises(BackupError, match="pg_restore"):
        postgres_backup.restore(**who, database="quebrado", data=broken)
    assert (
        _psql(
            postgres_container,
            "quebrado",
            "SELECT count(*) FROM pg_tables WHERE schemaname='public'",
        )
        == "0"
    )


@pytest.mark.integration
@pytest.mark.usefixtures("session_factory")  # cria as tabelas, mesmo rodando sozinho
def test_the_check_counts_every_table_of_the_dump(
    postgres_container: PostgresContainer,
) -> None:
    data = postgres_backup.dump(
        container_id(postgres_container),
        user=postgres_container.username,
        database=postgres_container.dbname,
    )

    counts = postgres_backup.restore_check(data).counts

    assert {"invites", "lending_settlements", "objectives", "sessions"} <= set(counts)
    assert "alembic_version" not in counts
