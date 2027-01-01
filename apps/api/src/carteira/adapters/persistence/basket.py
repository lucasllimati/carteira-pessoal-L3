"""Preços da cesta fixa da pessoa (ADR 0061). Toda consulta recebe o dono."""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import BasketPriceRow


class BasketRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for(self, user_id: uuid.UUID) -> Sequence[BasketPriceRow]:
        """Por produto, do preço mais antigo ao mais novo."""
        return self._session.scalars(
            select(BasketPriceRow)
            .where(BasketPriceRow.user_id == user_id)
            .order_by(BasketPriceRow.item, BasketPriceRow.on_date)
        ).all()

    def add(self, row: BasketPriceRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete(self, user_id: uuid.UUID, row_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(BasketPriceRow)
            .where(BasketPriceRow.user_id == user_id, BasketPriceRow.id == row_id)
            .returning(BasketPriceRow.id)
        )
        return found is not None
