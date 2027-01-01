"""Comunicados marcados pela pessoa (ADR 0060). Toda consulta recebe o dono."""

import uuid
from collections.abc import Collection, Mapping, Sequence
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import NoticeMarkRow


class NoticeMarkRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_rows(self, user_id: uuid.UUID) -> Sequence[NoticeMarkRow]:
        return self._session.scalars(
            select(NoticeMarkRow)
            .where(NoticeMarkRow.user_id == user_id)
            .order_by(NoticeMarkRow.day.desc(), NoticeMarkRow.key)
        ).all()

    def count(self, user_id: uuid.UUID) -> int:
        query = (
            select(func.count()).select_from(NoticeMarkRow).where(NoticeMarkRow.user_id == user_id)
        )
        return int(self._session.scalar(query) or 0)

    def save(self, user_id: uuid.UUID, rows: Sequence[Mapping[str, str | date | None]]) -> None:
        if not rows:
            return
        statement = insert(NoticeMarkRow).values([{"user_id": user_id, **row} for row in rows])
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "key"],
                set_={"status": statement.excluded.status, "updated_at": func.now()},
            )
        )

    def delete(self, user_id: uuid.UUID, keys: Collection[str]) -> None:
        self._session.execute(
            delete(NoticeMarkRow).where(
                NoticeMarkRow.user_id == user_id, NoticeMarkRow.key.in_(keys)
            )
        )
