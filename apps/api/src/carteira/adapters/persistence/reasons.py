"""Por que a pessoa comprou cada ativo (`purchase_reasons`). Tudo filtra por `user_id`."""

import uuid
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import PurchaseReasonRow


class PurchaseReasonRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for(self, user_id: uuid.UUID) -> Sequence[PurchaseReasonRow]:
        """Da compra mais nova para a mais antiga."""
        return self._session.scalars(
            select(PurchaseReasonRow)
            .where(PurchaseReasonRow.user_id == user_id)
            .order_by(
                PurchaseReasonRow.bought_on.desc(),
                PurchaseReasonRow.created_at.desc(),
                PurchaseReasonRow.id,
            )
        ).all()

    def count(self, user_id: uuid.UUID) -> int:
        query = select(func.count()).select_from(PurchaseReasonRow)
        return self._session.scalar(query.where(PurchaseReasonRow.user_id == user_id)) or 0

    def get(self, user_id: uuid.UUID, reason_id: uuid.UUID) -> PurchaseReasonRow | None:
        return self._session.scalar(
            select(PurchaseReasonRow).where(
                PurchaseReasonRow.user_id == user_id, PurchaseReasonRow.id == reason_id
            )
        )

    def add(self, row: PurchaseReasonRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete(self, row: PurchaseReasonRow) -> None:
        self._session.delete(row)
        self._session.flush()
