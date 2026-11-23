"""Backup: nome do arquivo, retenção (7 diários, 4 semanais, 12 mensais), cifra age e
autenticação pela chave mestra."""

import base64
from datetime import UTC, datetime, timedelta

import pytest

from carteira.core.backup import (
    BackupError,
    backup_name,
    decrypt,
    encrypt,
    new_key_pair,
    retained,
    seal,
    stamp_of,
    unseal,
)

MASTER = base64.b64encode(b"k" * 32).decode()
OTHER_MASTER = base64.b64encode(b"o" * 32).decode()


def at(day: str, hour: int = 6) -> datetime:
    """06:00 UTC = 03:00 em São Paulo (o horário do agendamento)."""
    return datetime.fromisoformat(day).replace(hour=hour, tzinfo=UTC)


def test_the_name_carries_the_utc_moment_and_reads_back() -> None:
    moment = datetime(2026, 11, 23, 3, 4, 5, tzinfo=UTC)

    name = backup_name(moment)

    assert name == "carteira-20261123T030405Z.dump.age"
    assert stamp_of(name) == moment


@pytest.mark.parametrize(
    "name",
    [
        "notas.txt",
        "carteira-2026.dump.age",
        "carteira-20261123T030405Z.dump",
        "../x.dump.age",
        "carteira-20261399T000000Z.dump.age",  # casa com o padrão, mas o mês 13 não existe
    ],
)
def test_other_files_are_not_backups(name: str) -> None:
    assert stamp_of(name) is None


def test_one_backup_per_day_keeps_seven_days_four_weeks_and_twelve_months() -> None:
    newest = at("2026-11-23")
    stamps = [newest - timedelta(days=n) for n in range(400)]

    kept = retained(stamps, newest)

    assert len({s.date() for s in kept if s >= newest - timedelta(days=6)}) == 7
    assert newest in kept
    assert len(kept) <= 7 + 4 + 12
    assert at("2026-01-31") in kept  # o mais recente de janeiro
    assert at("2026-01-30") not in kept
    assert min(kept) >= at("2025-12-01")  # 12 meses: de dezembro/2025 a novembro/2026


def test_several_backups_on_the_same_day_keep_only_the_latest() -> None:
    stamps = [at("2026-11-23", 7), at("2026-11-23", 15), at("2026-11-22", 15)]

    kept = retained(stamps, at("2026-11-23", 23))

    assert kept == {at("2026-11-23", 15), at("2026-11-22", 15)}


def test_days_are_counted_in_sao_paulo() -> None:
    """23h em São Paulo (02h UTC do dia seguinte) ainda é o mesmo dia local."""
    morning = at("2026-11-23", 6)  # 03h em São Paulo, dia 23
    night = datetime(2026, 11, 24, 2, 0, tzinfo=UTC)  # 23h em São Paulo, dia 23

    assert retained([morning, night], night) == {night}


def test_iso_year_change_keeps_both_days() -> None:
    """2026-12-31 e 2027-01-02 são da mesma semana ISO (2026-W53), mas de dias diferentes."""
    stamps = [at("2026-12-31"), at("2027-01-02")]

    assert retained(stamps, at("2027-01-02")) == set(stamps)


def test_fewer_backups_than_the_limits_keep_all() -> None:
    stamps = [at("2026-11-23"), at("2026-09-01"), at("2025-02-10")]

    assert retained(stamps, at("2026-11-23")) == set(stamps)


def test_future_dates_take_no_slot_and_are_never_dropped() -> None:
    """Arquivos com data no futuro (relógio errado ou plantados) não empurram os reais."""
    now = at("2026-11-23")
    real = [now - timedelta(days=n) for n in range(30)]
    future = [at(f"2099-{month:02d}-01") for month in range(1, 13)]

    kept = retained(real + future, now)

    assert set(future) <= kept
    assert kept - set(future) == retained(real, now)


def test_no_backups_keep_nothing() -> None:
    assert retained([], at("2026-11-23")) == set()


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


def test_a_sealed_backup_opens_with_the_same_master_key() -> None:
    private, public = new_key_pair()

    sealed = seal(b"PGDMP dados", recipient=public, master_key=MASTER)

    assert unseal(sealed, identity=private, master_key=MASTER) == b"PGDMP dados"


def test_a_backup_forged_with_only_the_public_key_is_refused() -> None:
    """Quem tem só a chave pública cifra, mas não forja o HMAC da chave mestra."""
    private, public = new_key_pair()
    forged = encrypt(b"PGDMP SQL plantado", public)

    with pytest.raises(BackupError, match="não foi gerado por este servidor"):
        unseal(forged, identity=private, master_key=MASTER)


def test_a_backup_from_another_master_key_is_refused() -> None:
    private, public = new_key_pair()
    sealed = seal(b"PGDMP dados", recipient=public, master_key=OTHER_MASTER)

    with pytest.raises(BackupError, match="APP_MASTER_KEY"):
        unseal(sealed, identity=private, master_key=MASTER)
