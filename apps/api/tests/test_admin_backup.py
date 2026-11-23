"""Backup pelo comando do administrador: dump dentro do container, cifra, retenção e
conferência por restauração num banco temporário (PostgreSQL real)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from carteira.adapters import postgres_backup
from carteira.adapters.persistence.repositories import UserRepository
from carteira.admin import (
    current_migration,
    decrypt_to,
    keygen,
    main,
    run_backup,
    run_check,
)
from carteira.core.backup import BackupError, backup_name, new_key_pair
from carteira.core.config import Settings

pytestmark = pytest.mark.integration

NOW = datetime(2026, 11, 23, 3, 0, tzinfo=UTC)


def settings_for(container: PostgresContainer, folder: Path, recipient: str) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        postgres_user=container.username,
        postgres_db=container.dbname,
        backup_dir=str(folder),
        backup_age_recipient=recipient,
    )


def container_id(container: PostgresContainer) -> str:
    return str(container.get_wrapped_container().id)


def test_backup_and_check_round_trip(
    postgres_container: PostgresContainer,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    with session_factory.begin() as session:
        UserRepository(session).add("ana@example.com", "hash-qualquer")
    identity_file = tmp_path / "chave.txt"
    public = keygen(identity_file)
    settings = settings_for(postgres_container, tmp_path / "backups", public)

    written, removed = run_backup(settings, container=container_id(postgres_container), now=NOW)

    assert written.name == backup_name(NOW)
    assert not written.read_bytes().startswith(b"PGDMP")  # cifrado, nunca em claro
    assert removed == []
    result = run_check(settings, written, identity_file, container=container_id(postgres_container))
    assert result.counts["users"] == 1
    assert result.counts["portfolios"] == 1
    assert result.migration == current_migration()


def test_backup_refuses_without_the_public_key(
    postgres_container: PostgresContainer, tmp_path: Path
) -> None:
    settings = settings_for(postgres_container, tmp_path, "")

    with pytest.raises(BackupError, match="BACKUP_AGE_RECIPIENT"):
        run_backup(settings, container=container_id(postgres_container), now=NOW)

    assert list(tmp_path.iterdir()) == []


def test_dump_from_a_missing_container_is_a_clear_error(database_url: str) -> None:
    with pytest.raises(BackupError, match="pg_dump"):
        postgres_backup.dump("container-que-nao-existe", user="carteira", database="carteira")


def test_prune_keeps_the_retention_and_never_touches_other_files(tmp_path: Path) -> None:
    for day in range(40):
        (tmp_path / backup_name(NOW - timedelta(days=day))).write_bytes(b"x")
    (tmp_path / "notas.txt").write_text("minhas notas", encoding="utf-8")

    removed = postgres_backup.prune(tmp_path)

    left = sorted(path.name for path in tmp_path.iterdir())
    assert "notas.txt" in left
    assert backup_name(NOW) in left
    assert len(left) - 1 + len(removed) == 40
    assert len(left) - 1 <= 7 + 4 + 12


def test_keygen_never_overwrites_a_key(tmp_path: Path) -> None:
    out = tmp_path / "chave.txt"
    out.write_text("chave antiga", encoding="utf-8")

    with pytest.raises(FileExistsError):
        keygen(out)

    assert out.read_text(encoding="utf-8") == "chave antiga"


def test_check_with_the_wrong_key_says_so(
    postgres_container: PostgresContainer, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, public = new_key_pair()
    other_file = tmp_path / "outra.txt"
    keygen(other_file)
    sealed = postgres_backup.write(tmp_path, b"PGDMP falso", recipient=public, now=NOW)

    code = main(["backup-check", str(sealed), "--identity", str(other_file), "--container", "x"])

    assert code == 1
    assert "não abre com essa chave" in capsys.readouterr().err


def test_decrypt_writes_the_plain_dump_once(tmp_path: Path) -> None:
    identity_file = tmp_path / "chave.txt"
    public = keygen(identity_file)
    sealed = postgres_backup.write(tmp_path, b"PGDMP dados", recipient=public, now=NOW)
    out = tmp_path / "restaurar.dump"

    decrypt_to(sealed, identity_file, out)

    assert out.read_bytes() == b"PGDMP dados"
    with pytest.raises(FileExistsError):
        decrypt_to(sealed, identity_file, out)
