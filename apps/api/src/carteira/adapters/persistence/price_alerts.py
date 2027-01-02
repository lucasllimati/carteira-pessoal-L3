"""Alertas de preço da pessoa (ADR 0062). Toda consulta recebe o dono."""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import PriceAlertRow


class PriceAlertRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for(self, user_id: uuid.UUID) -> Sequence[PriceAlertRow]:
        return self._session.scalars(
            select(PriceAlertRow)
            .where(PriceAlertRow.user_id == user_id)
            .order_by(PriceAlertRow.ticker, PriceAlertRow.price, PriceAlertRow.id)
        ).all()

    def add(self, row: PriceAlertRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete(self, user_id: uuid.UUID, alert_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(PriceAlertRow)
            .where(PriceAlertRow.user_id == user_id, PriceAlertRow.id == alert_id)
            .returning(PriceAlertRow.id)
        )
        return found is not None
