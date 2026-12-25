"""Prazo da sessão: 14 dias sem uso, renovada pelo uso até 90 dias depois do login."""

import uuid
from datetime import UTC, datetime, timedelta

from carteira.application.auth import OpenSession, renewed_until

LOGIN = datetime(2026, 12, 1, 12, tzinfo=UTC)


def test_use_pushes_the_deadline_fourteen_days_ahead() -> None:
    now = LOGIN + timedelta(days=10)

    assert renewed_until(LOGIN, now) == now + timedelta(days=14)


def test_renewal_stops_ninety_days_after_the_login() -> None:
    limit = LOGIN + timedelta(days=90)

    assert renewed_until(LOGIN, LOGIN + timedelta(days=76)) == limit
    assert renewed_until(LOGIN, LOGIN + timedelta(days=89)) == limit


def test_use_is_written_at_most_once_an_hour() -> None:
    session = OpenSession(uuid.uuid4(), created_at=LOGIN, last_seen_at=LOGIN)

    assert not session.needs_touch(LOGIN + timedelta(minutes=59, seconds=59))
    assert session.needs_touch(LOGIN + timedelta(hours=1))
