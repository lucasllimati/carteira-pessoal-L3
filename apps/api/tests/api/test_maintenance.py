"""Limpeza periódica do que venceu na autenticação (sessões, desafios do 2FA, links)."""

import asyncio
import base64
import logging
import time
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.models import AuditEventRow
from carteira.adapters.persistence.repositories import AuditRepository, UserRepository
from carteira.api import maintenance
from carteira.api.deps import get_session_factory
from carteira.api.main import create_app
from carteira.application.maintenance import PurgeResult
from carteira.core.config import AppEnv, Settings


def _settings(minutes: int, *, audit_days: int = 730) -> Settings:
    return Settings(
        _env_file=None,
        app_env=AppEnv.LOCAL,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="db-password",
        auth_cleanup_interval_minutes=minutes,
        audit_retention_days=audit_days,
    )


def test_interval_defaults_to_one_hour_and_stays_within_a_week() -> None:
    assert Settings(_env_file=None).auth_cleanup_interval_minutes == 60
    assert _settings(7 * 24 * 60).auth_cleanup_interval_minutes == 7 * 24 * 60
    for wrong in (-1, 7 * 24 * 60 + 1):
        with pytest.raises(ValueError, match="auth_cleanup_interval_minutes"):
            _settings(wrong)


def test_run_every_runs_at_start_and_repeats_until_stopped() -> None:
    calls: list[int] = []

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            maintenance.run_every(lambda: calls.append(1), interval_seconds=0.01, stop=stop)
        )
        while len(calls) < 3:
            await asyncio.sleep(0.005)
        stop.set()
        await asyncio.wait_for(task, timeout=1)

    asyncio.run(scenario())

    assert len(calls) >= 3


def test_run_every_survives_a_failing_job_without_logging_its_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    calls: list[int] = []

    def flaky() -> None:
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("detalhe interno ana@example.com")

    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(maintenance.run_every(flaky, interval_seconds=0.01, stop=stop))
        while len(calls) < 2:
            await asyncio.sleep(0.005)
        stop.set()
        await asyncio.wait_for(task, timeout=1)

    with caplog.at_level(logging.WARNING, logger="carteira.api.maintenance"):
        asyncio.run(scenario())

    assert len(calls) >= 2
    assert "RuntimeError" in caplog.text
    assert "ana@example.com" not in caplog.text


def test_stop_interrupts_a_long_wait() -> None:
    async def scenario() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            maintenance.run_every(lambda: None, interval_seconds=3600, stop=stop)
        )
        await asyncio.sleep(0.01)
        stop.set()
        await asyncio.wait_for(task, timeout=1)

    asyncio.run(scenario())


def _fake_factory() -> sessionmaker[Session]:
    return sessionmaker()


def test_lifespan_starts_the_cleanup_with_the_app_factory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []
    days: list[object] = []
    factory = _fake_factory()

    def fake(f: object, **kwargs: object) -> PurgeResult:
        seen.append(f)
        days.append(kwargs["audit_days"])
        return PurgeResult(0, 0, 0, 0, 0, 0)

    monkeypatch.setattr(maintenance, "purge_expired_auth", fake)
    app = create_app(_settings(60, audit_days=365))
    app.dependency_overrides[get_session_factory] = lambda: factory

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        for _ in range(100):
            if seen:
                break
            time.sleep(0.01)

    assert seen == [factory]
    assert days == [365]


def test_lifespan_skips_the_cleanup_when_the_interval_is_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []
    monkeypatch.setattr(maintenance, "purge_expired_auth", lambda f, **_: seen.append(f))

    with TestClient(create_app(_settings(0))) as client:
        assert client.get("/health").status_code == 200

    assert seen == []


@pytest.mark.integration
def test_purge_removes_expired_sessions(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    response = api.post(
        "/auth/register",
        json={"email": "ana@example.com", "password": "cavalo bateria grampo correto"},
        headers={"x-carteira-client": "web"},
    )
    assert response.status_code == 201

    today = maintenance.purge_expired_auth(session_factory, audit_days=730, now=datetime.now(UTC))
    assert today.sessions == 0
    assert api.get("/auth/me").status_code == 200

    later = maintenance.purge_expired_auth(
        session_factory, audit_days=730, now=datetime.now(UTC) + timedelta(days=400)
    )
    assert later.sessions >= 1
    assert api.get("/auth/me").status_code == 401


@pytest.mark.integration
def test_purge_keeps_what_is_still_valid(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    from carteira.admin import issue_invite, issue_reset_link  # noqa: PLC0415

    api.post(
        "/auth/register",
        json={"email": "bia@example.com", "password": "cavalo bateria grampo correto"},
        headers={"x-carteira-client": "web"},
    )
    now = datetime.now(UTC)
    issue_invite(session_factory, base_url="http://localhost:3000", now=now)
    issue_reset_link(session_factory, "bia@example.com", base_url="http://localhost:3000", now=now)

    def purge(after: timedelta) -> PurgeResult:
        return maintenance.purge_expired_auth(session_factory, audit_days=730, now=now + after)

    # Link (30 min) e convite (7 dias) ainda valem: nada sai.
    assert purge(timedelta(minutes=29)) == PurgeResult(0, 0, 0, 0, 0, 0)
    # O link venceu; o convite ainda vale.
    assert purge(timedelta(minutes=31)).resets == 1
    # Convite vencido há 23 dias: ainda aparece no `invite-list`.
    assert purge(timedelta(days=30)).invites == 0
    # Vencido há mais de 30 dias: sai.
    assert purge(timedelta(days=38)).invites == 1


def test_audit_retention_defaults_to_two_years_with_a_floor() -> None:
    assert Settings(_env_file=None).audit_retention_days == 730
    with pytest.raises(ValueError, match="audit_retention_days"):
        _settings(60, audit_days=29)


def _audit(factory: sessionmaker[Session], user_id: object, ages: list[timedelta]) -> datetime:
    now = datetime.now(UTC)
    with factory.begin() as session:
        for age in ages:
            session.add(
                AuditEventRow(user_id=user_id, action="test", detail="evento", created_at=now - age)
            )
    return now


@pytest.mark.integration
def test_purge_removes_audit_events_older_than_the_retention(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        ana = UserRepository(session).add("ana@example.com", "hash")
        bia = UserRepository(session).add("bia@example.com", "hash")
    assert ana is not None
    assert bia is not None
    now = _audit(session_factory, ana.id, [timedelta(days=1), timedelta(days=729)])
    _audit(session_factory, ana.id, [timedelta(days=731)])
    _audit(session_factory, bia.id, [timedelta(days=800), timedelta(days=10)])

    gone = maintenance.purge_expired_auth(session_factory, audit_days=730, now=now)

    assert gone.audit_events == 2
    with session_factory.begin() as session:
        left = session.scalars(select(AuditEventRow.created_at)).all()
    assert len(left) == 3
    assert all(now - moment < timedelta(days=730) for moment in left)
    # Repetir não apaga mais nada.
    assert (
        maintenance.purge_expired_auth(session_factory, audit_days=730, now=now).audit_events == 0
    )


@pytest.mark.integration
def test_audit_export_reads_in_pages_and_only_the_person(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        ana = UserRepository(session).add("ana@example.com", "hash")
        bia = UserRepository(session).add("bia@example.com", "hash")
    assert ana is not None
    assert bia is not None
    moment = datetime(2026, 12, 1, 12, tzinfo=UTC)
    # Três eventos no mesmo instante, na fronteira da página: o desempate é o id.
    ages = [timedelta(0), timedelta(days=1), timedelta(days=1), timedelta(days=1)]
    with session_factory.begin() as session:
        for age in [*ages, timedelta(days=2)]:
            session.add(
                AuditEventRow(user_id=ana.id, action="t", detail="e", created_at=moment - age)
            )
        session.add(AuditEventRow(user_id=bia.id, action="t", detail="e", created_at=moment))

    with session_factory.begin() as session:
        repo = AuditRepository(session)
        paged = [row.id for row in repo.iter_all(ana.id, page_size=2)]
        whole = [row.id for row in repo.recent(ana.id, limit=100)]

    assert len(paged) == 5
    assert paged == whole  # mesma ordem, sem repetir nem pular nas fronteiras das páginas
