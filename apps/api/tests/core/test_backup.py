"""Backup: nome do arquivo, retenção (7 diários, 4 semanais, 12 mensais) e cifra age."""

from datetime import UTC, datetime, timedelta

import pytest

from carteira.core.backup import (
    BackupError,
    backup_name,
    decrypt,
    encrypt,
    new_key_pair,
    retained,
    stamp_of,
)


def at(day: str, hour: int = 3) -> datetime:
    return datetime.fromisoformat(day).replace(hour=hour, tzinfo=UTC)


def test_the_name_carries_the_utc_moment_and_reads_back() -> None:
    moment = datetime(2026, 11, 23, 3, 4, 5, tzinfo=UTC)

    name = backup_name(moment)

    assert name == "carteira-20261123T030405Z.dump.age"
    assert stamp_of(name) == moment


@pytest.mark.parametrize(
    "name",
    ["notas.txt", "carteira-2026.dump.age", "carteira-20261123T030405Z.dump", "../x.dump.age"],
)
def test_other_files_are_not_backups(name: str) -> None:
    assert stamp_of(name) is None


def test_one_backup_per_day_keeps_seven_days_four_weeks_and_twelve_months() -> None:
    newest = at("2026-11-23")
    stamps = [newest - timedelta(days=n) for n in range(400)]

    kept = retained(stamps)

    days = {s.date() for s in kept if s >= newest - timedelta(days=6)}
    assert len(days) == 7
    assert newest in kept
    assert len(kept) <= 7 + 4 + 12
    assert at("2026-01-31") in kept  # o mais recente de janeiro
    assert at("2026-01-30") not in kept
    assert min(kept) >= at("2025-12-01")  # 12 meses: de dezembro/2025 a novembro/2026


def test_several_backups_on_the_same_day_keep_only_the_latest() -> None:
    stamps = [at("2026-11-23", 1), at("2026-11-23", 9), at("2026-11-22", 9)]

    assert retained(stamps) == {at("2026-11-23", 9), at("2026-11-22", 9)}


def test_no_backups_keep_nothing() -> None:
    assert retained([]) == set()


def test_encrypt_for_the_public_key_and_decrypt_with_the_private_one() -> None:
    private, public = new_key_pair()

    sealed = encrypt(b"PGDMP dados", public)

    assert b"PGDMP" not in sealed
    assert decrypt(sealed, private) == b"PGDMP dados"


def test_another_key_does_not_open_the_backup() -> None:
    _, public = new_key_pair()
    other, _ = new_key_pair()
    sealed = encrypt(b"PGDMP dados", public)

    with pytest.raises(BackupError, match="chave"):
        decrypt(sealed, other)


@pytest.mark.parametrize("recipient", ["", "age1invalida", "ssh-ed25519 AAAA"])
def test_an_invalid_public_key_is_refused(recipient: str) -> None:
    with pytest.raises(BackupError):
        encrypt(b"PGDMP", recipient)
