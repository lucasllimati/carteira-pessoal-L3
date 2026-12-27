"""Aparelhos que recebem avisos e os avisos já mandados (ADR 0038).

Tudo filtra por `user_id`, menos `claim`, da tarefa que confere todas as pessoas.
"""

import uuid
from collections.abc import Collection, Sequence
from datetime import date, datetime

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import PhoneDeviceRow, PhoneNoticeRow


class PhoneRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for(self, user_id: uuid.UUID) -> Sequence[PhoneDeviceRow]:
        return self._session.scalars(
            select(PhoneDeviceRow)
            .where(PhoneDeviceRow.user_id == user_id)
            .order_by(PhoneDeviceRow.created_at, PhoneDeviceRow.id)
        ).all()

    def save(
        self, user_id: uuid.UUID, endpoint: str, *, label: str | None, prices: bool
    ) -> uuid.UUID:
        """Liga o aparelho. O mesmo navegador com outra conta passa para ela: avisos de duas
        pessoas nunca chegam ao mesmo aparelho."""
        values = {"user_id": user_id, "label": label, "prices": prices}
        return self._session.execute(
            insert(PhoneDeviceRow)
            .values(id=uuid.uuid4(), endpoint=endpoint, **values)
            .on_conflict_do_update(index_elements=["endpoint"], set_=values)
            .returning(PhoneDeviceRow.id)
        ).scalar_one()

    def remove(self, user_id: uuid.UUID, device_id: uuid.UUID) -> bool:
        return (
            self._session.scalar(
                delete(PhoneDeviceRow)
                .where(PhoneDeviceRow.id == device_id, PhoneDeviceRow.user_id == user_id)
                .returning(PhoneDeviceRow.id)
            )
            is not None
        )

    def claim(self, today: date) -> set[uuid.UUID]:
        """Quem ainda não foi conferido hoje, já marcado: outro processo não pega de novo."""
        return set(
            self._session.scalars(
                update(PhoneDeviceRow)
                .where(or_(PhoneDeviceRow.checked_on.is_(None), PhoneDeviceRow.checked_on < today))
                .values(checked_on=today)
                .returning(PhoneDeviceRow.user_id)
            )
        )

    def sent_keys(self, user_id: uuid.UUID) -> set[str]:
        return set(
            self._session.scalars(
                select(PhoneNoticeRow.key).where(PhoneNoticeRow.user_id == user_id)
            )
        )

    def record(  # noqa: PLR0917 - um campo por coluna
        self,
        user_id: uuid.UUID,
        key: str,
        title: str,
        url: str,
        at: datetime,
        detail: bytes | None = None,
    ) -> None:
        values = {"title": title, "url": url, "sent_at": at, "detail": detail}
        self._session.execute(
            insert(PhoneNoticeRow)
            .values(user_id=user_id, key=key, **values)
            .on_conflict_do_update(index_elements=["user_id", "key"], set_=values)
        )

    def forget(self, user_id: uuid.UUID, keys: Collection[str]) -> None:
        self._session.execute(
            delete(PhoneNoticeRow).where(
                PhoneNoticeRow.user_id == user_id, PhoneNoticeRow.key.in_(keys)
            )
        )

    def forget_details(self, user_id: uuid.UUID) -> None:
        """Desligou a opção: os textos com nomes e valores somem na hora."""
        self._session.execute(
            update(PhoneNoticeRow).where(PhoneNoticeRow.user_id == user_id).values(detail=None)
        )

    def forget_before(self, limit: datetime) -> None:
        self._session.execute(delete(PhoneNoticeRow).where(PhoneNoticeRow.sent_at < limit))

    def latest(self, user_id: uuid.UUID, since: datetime) -> Sequence[PhoneNoticeRow]:
        """Os avisos da última vez, se ela foi depois de `since`."""
        newest = (
            select(func.max(PhoneNoticeRow.sent_at))
            .where(PhoneNoticeRow.user_id == user_id)
            .scalar_subquery()
        )
        return self._session.scalars(
            select(PhoneNoticeRow)
            .where(
                PhoneNoticeRow.user_id == user_id,
                PhoneNoticeRow.sent_at == newest,
                PhoneNoticeRow.sent_at >= since,
            )
            .order_by(PhoneNoticeRow.key)
        ).all()
