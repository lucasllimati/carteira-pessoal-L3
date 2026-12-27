"""Saldos do FGTS informados (`fgts_balances`). Tudo filtra por `user_id`."""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import FgtsBalanceRow


class FgtsRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for(self, user_id: uuid.UUID) -> Sequence[FgtsBalanceRow]:
        """Por empregador, do saldo mais novo ao mais antigo."""
        return self._session.scalars(
            select(FgtsBalanceRow)
            .where(FgtsBalanceRow.user_id == user_id)
            .order_by(FgtsBalanceRow.employer, FgtsBalanceRow.on_date.desc())
        ).all()

    def add(self, row: FgtsBalanceRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete(self, user_id: uuid.UUID, row_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(FgtsBalanceRow)
            .where(FgtsBalanceRow.user_id == user_id, FgtsBalanceRow.id == row_id)
            .returning(FgtsBalanceRow.id)
        )
        return found is not None
