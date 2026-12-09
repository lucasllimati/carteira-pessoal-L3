"""Comandos de backup do administrador: chave, backup autenticado, conferência e
restauração (os que precisam do PostgreSQL usam o container de teste)."""

import base64
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from carteira.adapters.persistence.repositories import UserRepository
from carteira.admin import current_migration, keygen, main, run_backup, run_check, run_copy
from carteira.core.backup import BackupError, backup_name, encrypt, new_key_pair
from carteira.core.config import Settings, get_settings

NOW = datetime(2026, 11, 23, 6, 0, tzinfo=UTC)
MASTER = base64.b64encode(b"k" * 32).decode()


def settings_for(
    folder: Path, recipient: str, container: PostgresContainer | None = None
) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]  # parâmetro do pydantic-settings, fora da assinatura
        app_master_key=SecretStr(MASTER),
        postgres_user=container.username if container else "carteira",
        postgres_db=container.dbname if container else "carteira",
        backup_dir=str(folder),
        backup_age_recipient=recipient,
    )


def test_keygen_never_overwrites_a_key(tmp_path: Path) -> None:
    out = tmp_path / "chave.agekey"
    out.write_text("chave antiga", encoding="utf-8")

    with pytest.raises(FileExistsError):
        keygen(out, forbidden=[])

    assert out.read_text(encoding="utf-8") == "chave antiga"


def test_keygen_refuses_the_repository_and_the_backup_folder(tmp_path: Path) -> None:
    backups = tmp_path / "backups"

    with pytest.raises(BackupError, match="fora do repositório"):
        keygen(backups / "chave.agekey", forbidden=[backups])

    assert not (backups / "chave.agekey").exists()


def test_backup_refuses_without_the_public_key(tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="BACKUP_AGE_RECIPIENT"):
        run_backup(settings_for(tmp_path, ""), container="qualquer", now=NOW)

    assert list(tmp_path.iterdir()) == []


def test_a_backup_before_migrating_prunes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.adapters import postgres_backup  # noqa: PLC0415

    monkeypatch.setattr(postgres_backup, "dump", lambda *_, **__: b"PGDMP inventado")
    public = keygen(tmp_path / "chave.agekey", forbidden=[])
    settings = settings_for(tmp_path / "backups", public)
    first, _ = run_backup(settings, container="qualquer", now=NOW)

    second, pruned = run_backup(
        settings, container="qualquer", now=NOW + timedelta(hours=1), prune=False
    )

    assert first.exists()
    assert second.exists()
    assert pruned.removed == []


def test_restore_needs_an_explicit_yes(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["backup-restore", str(tmp_path / "x.dump.age"), "--identity", "k"])

    assert code == 1
    assert "--yes" in capsys.readouterr().err


def test_check_refuses_a_backup_forged_with_the_public_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identity_file = tmp_path / "chave.agekey"
    public = keygen(identity_file, forbidden=[])
    forged = tmp_path / backup_name(NOW)
    forged.write_bytes(encrypt(b"PGDMP SQL plantado", public))
    monkeypatch.setattr(
        "carteira.adapters.postgres_backup.restore_check",
        lambda _: pytest.fail("um backup forjado não pode chegar ao pg_restore"),
    )

    with pytest.raises(BackupError, match="não foi gerado por este servidor"):
        run_check(settings_for(tmp_path, public), forged, identity_file)


@pytest.mark.integration
def test_backup_and_check_round_trip(
    postgres_container: PostgresContainer,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    with session_factory.begin() as session:
        UserRepository(session).add("ana@example.com", "hash-qualquer")
    identity_file = tmp_path / "chave.agekey"
    public = keygen(identity_file, forbidden=[])
    settings = settings_for(tmp_path / "backups", public, postgres_container)

    written, pruned = run_backup(
        settings, container=str(postgres_container.get_wrapped_container().id), now=NOW
    )

    assert written.name == backup_name(NOW)
    assert not written.read_bytes().startswith(b"PGDMP")  # cifrado, nunca em claro
    assert pruned.removed == []
    result = run_check(settings, written, identity_file)
    assert (result.counts["users"], result.counts["portfolios"]) == (1, 1)
    # Finanças e metas também são contadas (vazias aqui, mas presentes no dump).
    assert {"finance_transactions", "financial_goals"} <= set(result.counts)
    assert result.migration == current_migration()


def test_another_key_cannot_check_the_backup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Igual ao CI: sem o `.env` da máquina (outra pasta) e com uma chave de teste. As
    # configurações ficam em cache na sessão (`get_settings`): limpa antes e depois, senão
    # vale a chave de quem montou o cache primeiro (o `.env` local, ou nada no CI).
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    monkeypatch.setenv("APP_MASTER_KEY", MASTER)
    _, public = new_key_pair()
    other_file = tmp_path / "outra.agekey"
    keygen(other_file, forbidden=[])
    sealed = tmp_path / backup_name(NOW)
    sealed.write_bytes(encrypt(b"PGDMP", public))

    try:
        code = main(["backup-check", str(sealed), "--identity", str(other_file)])
    finally:
        get_settings.cache_clear()

    assert code == 1
    assert "chave" in capsys.readouterr().err


def _fake_dump(monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.adapters import postgres_backup  # noqa: PLC0415

    monkeypatch.setattr(postgres_backup, "dump", lambda *_, **__: b"PGDMP inventado")


def test_the_second_copy_is_off_by_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _fake_dump(monkeypatch)
    public = keygen(tmp_path / "chave.agekey", forbidden=[])
    settings = settings_for(tmp_path / "backups", public)
    written, _ = run_backup(settings, container="qualquer", now=NOW)

    assert run_copy(settings, written, now=NOW) is None


def test_the_second_copy_is_the_same_encrypted_file_with_the_same_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_dump(monkeypatch)
    public = keygen(tmp_path / "chave.agekey", forbidden=[])
    settings = settings_for(tmp_path / "backups", public).model_copy(
        update={"backup_copy_dir": str(tmp_path / "copia")}
    )
    # Dois backups antigos do mesmo dia na cópia: a retenção guarda só o mais novo do dia.
    (tmp_path / "copia").mkdir()
    old = tmp_path / "copia" / backup_name(NOW - timedelta(days=3, hours=1))
    old.write_bytes(b"antigo")
    (tmp_path / "copia" / backup_name(NOW - timedelta(days=3))).write_bytes(b"mais novo")

    written, _ = run_backup(settings, container="qualquer", now=NOW)
    copied = run_copy(settings, written, now=NOW)

    assert copied is not None
    assert copied.path == tmp_path / "copia" / written.name
    assert copied.path.read_bytes() == written.read_bytes()  # cifrado, byte a byte
    assert not copied.path.read_bytes().startswith(b"PGDMP")
    assert copied.pruned.removed == [old]
    assert not any(p.name.endswith(".parcial") for p in (tmp_path / "copia").iterdir())


def test_the_second_copy_refuses_the_repository_and_the_main_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.admin import REPOSITORY  # noqa: PLC0415

    dumped: list[int] = []
    monkeypatch.setattr(
        "carteira.adapters.postgres_backup.dump", lambda *_, **__: dumped.append(1) or b"PGDMP"
    )
    public = keygen(tmp_path / "chave.agekey", forbidden=[])
    base = settings_for(tmp_path / "backups", public)
    inside = base.model_copy(update={"backup_copy_dir": str(REPOSITORY / "backups-copia")})
    same = base.model_copy(update={"backup_copy_dir": str(tmp_path / "backups")})
    nested = base.model_copy(update={"backup_copy_dir": str(tmp_path / "backups" / "copia")})

    with pytest.raises(BackupError, match="fora do repositório"):
        run_backup(inside, container="qualquer", now=NOW)
    with pytest.raises(BackupError, match="outra pasta"):
        run_backup(same, container="qualquer", now=NOW)
    with pytest.raises(BackupError, match="outra pasta"):
        run_backup(nested, container="qualquer", now=NOW)

    assert dumped == []  # recusa antes do dump
    assert not (REPOSITORY / "backups-copia").exists()


def test_a_failed_second_copy_keeps_the_main_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _fake_dump(monkeypatch)
    public = keygen(tmp_path / "chave.agekey", forbidden=[])
    blocker = tmp_path / "arquivo"
    blocker.write_text("não é pasta", encoding="utf-8")
    settings = settings_for(tmp_path / "backups", public).model_copy(
        update={"backup_copy_dir": str(blocker / "copia")}
    )

    written, _ = run_backup(settings, container="qualquer", now=NOW)
    copied = run_copy(settings, written, now=NOW)

    assert copied is not None
    assert copied.failed
    assert written.exists()


def test_keygen_also_refuses_the_copy_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    monkeypatch.setenv("BACKUP_COPY_DIR", str(tmp_path / "copia"))
    try:
        code = main(["backup-keygen", "--out", str(tmp_path / "copia" / "chave.agekey")])
    finally:
        get_settings.cache_clear()

    assert code == 1
    assert "fora do repositório" in capsys.readouterr().err


def test_backups_stay_valid_after_the_master_key_changes(tmp_path: Path) -> None:
    """A assinatura usa a chave dos HMACs: com APP_HASH_KEY = mestra antiga, o backup de
    antes da troca continua aceito com a mestra nova."""
    from carteira.core.backup import seal, unseal  # noqa: PLC0415

    private, public = new_key_pair()
    before = settings_for(tmp_path, public)
    after = before.model_copy(
        update={
            "app_master_key": SecretStr(base64.b64encode(b"n" * 32).decode()),
            "app_hash_key": SecretStr(MASTER),
        }
    )
    sealed = seal(b"PGDMP dados", recipient=public, auth_key=before.hash_key)

    assert unseal(sealed, identity=private, auth_key=after.hash_key) == b"PGDMP dados"


def test_the_copy_never_follows_a_planted_link(tmp_path: Path) -> None:
    from carteira.adapters import postgres_backup  # noqa: PLC0415

    written = tmp_path / backup_name(NOW)
    written.write_bytes(b"cifrado")
    folder = tmp_path / "copia"
    folder.mkdir()
    partial = folder / (written.name + ".parcial")
    target = tmp_path / "alvo"
    try:
        partial.symlink_to(target)
    except OSError:
        pytest.skip("sem permissão para criar link neste sistema")

    copied = postgres_backup.copy(written, folder)

    assert copied.read_bytes() == b"cifrado"
    assert not target.exists()
