"""Consultas da tela Administração (ADR 0033): contas e aparelhos, nunca dado financeiro."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import (
    AuditEventRow,
    PasskeyRow,
    SessionRow,
    UserRow,
    UserTotpRow,
)


@dataclass(frozen=True, slots=True)
class Device:
    label: str | None
    last_seen_at: datetime


@dataclass(frozen=True, slots=True)
class PersonRow:
    id: uuid.UUID
    email: str
    created_at: datetime
    is_admin: bool
    two_factor: bool
    passkeys: int
    devices: tuple[Device, ...] = ()


class AdminRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def is_admin(self, user_id: uuid.UUID) -> bool:
        return bool(self._session.scalar(select(UserRow.is_admin).where(UserRow.id == user_id)))

    def set_admin(self, user_id: uuid.UUID, *, value: bool) -> None:
        self._session.execute(update(UserRow).where(UserRow.id == user_id).values(is_admin=value))

    def unlocked_until(self, user_id: uuid.UUID, token_hash: str) -> datetime | None:
        return self._session.scalar(
            select(SessionRow.admin_until).where(
                SessionRow.token_hash == token_hash, SessionRow.user_id == user_id
            )
        )

    def unlock(self, user_id: uuid.UUID, token_hash: str, until: datetime) -> None:
        self._session.execute(
            update(SessionRow)
            .where(SessionRow.token_hash == token_hash, SessionRow.user_id == user_id)
            .values(admin_until=until)
        )

    def lock_all(self, user_id: uuid.UUID) -> None:
        self._session.execute(
            update(SessionRow).where(SessionRow.user_id == user_id).values(admin_until=None)
        )

    def person(self, person_id: uuid.UUID) -> PersonRow | None:
        found = self._people(person_id)
        return found[0] if found else None

    def people(self, now: datetime) -> list[PersonRow]:
        """Todas as contas, da mais antiga à mais nova, com os aparelhos ainda conectados."""
        devices: defaultdict[uuid.UUID, list[Device]] = defaultdict(list)
        for user_id, label, seen in self._session.execute(
            select(SessionRow.user_id, SessionRow.device, SessionRow.last_seen_at)
            .where(SessionRow.expires_at > now)
            .order_by(SessionRow.last_seen_at.desc(), SessionRow.id)
        ):
            devices[user_id].append(Device(label, seen))
        return [
            PersonRow(
                p.id,
                p.email,
                p.created_at,
                p.is_admin,
                p.two_factor,
                p.passkeys,
                tuple(devices[p.id]),
            )
            for p in self._people()
        ]

    def _people(self, only: uuid.UUID | None = None) -> list[PersonRow]:
        keys = (
            select(func.count())
            .select_from(PasskeyRow)
            .where(PasskeyRow.user_id == UserRow.id)
            .scalar_subquery()
        )
        query = (
            select(
                UserRow.id,
                UserRow.email,
                UserRow.created_at,
                UserRow.is_admin,
                UserTotpRow.enabled_at.is_not(None),
                keys,
            )
            .outerjoin(UserTotpRow, UserTotpRow.user_id == UserRow.id)
            .order_by(UserRow.created_at, UserRow.id)
        )
        if only is not None:
            query = query.where(UserRow.id == only)
        return [PersonRow(*row) for row in self._session.execute(query)]

    def recent_events(self, actions: Sequence[str], limit: int) -> list[tuple[str, str, datetime]]:
        rows = self._session.execute(
            select(UserRow.email, AuditEventRow.action, AuditEventRow.created_at)
            .join(UserRow, UserRow.id == AuditEventRow.user_id)
            .where(AuditEventRow.action.in_(actions))
            .order_by(AuditEventRow.created_at.desc(), AuditEventRow.id)
            .limit(limit)
        )
        return [(email, action, at) for email, action, at in rows]

    def migration(self) -> str | None:
        """A última migração aplicada no banco."""
        found = self._session.scalar(text("SELECT version_num FROM alembic_version"))
        return None if found is None else str(found)
