"""DARF e prejuízo de partida."""

import uuid
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from carteira.adapters.persistence.models import (
    DarfPaymentRow,
    TaxOpeningLossRow,
)


class TaxRepository:
    """Dados fiscais que só a pessoa informa: prejuízo a compensar de antes do ledger, por
    grupo, e DARFs pagos (sempre do usuário da sessão)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def opening_losses(self, user_id: uuid.UUID) -> dict[str, Decimal]:
        rows = self._session.execute(
            select(TaxOpeningLossRow.pool, TaxOpeningLossRow.amount).where(
                TaxOpeningLossRow.user_id == user_id
            )
        ).all()
        return dict(rows)

    def set_opening_losses(self, user_id: uuid.UUID, losses: Mapping[str, Decimal]) -> None:
        """Grava cada grupo (zero apaga a linha): um upsert por grupo."""
        for pool, amount in sorted(losses.items()):
            if amount == 0:
                self._session.execute(
                    delete(TaxOpeningLossRow).where(
                        TaxOpeningLossRow.user_id == user_id, TaxOpeningLossRow.pool == pool
                    )
                )
                continue
            statement = insert(TaxOpeningLossRow).values(user_id=user_id, pool=pool, amount=amount)
            self._session.execute(
                statement.on_conflict_do_update(
                    index_elements=["user_id", "pool"],
                    set_={"amount": statement.excluded.amount, "updated_at": func.now()},
                )
            )

    def list_rows(self, user_id: uuid.UUID) -> Sequence[TaxOpeningLossRow]:
        """Linhas como estão gravadas, para a exportação."""
        return self._session.scalars(
            select(TaxOpeningLossRow)
            .where(TaxOpeningLossRow.user_id == user_id)
            .order_by(TaxOpeningLossRow.pool)
        ).all()

    def payments(self, user_id: uuid.UUID) -> dict[date, DarfPaymentRow]:
        """Pagamentos de DARF da pessoa, pelo primeiro dia do mês de apuração."""
        rows = self._session.scalars(
            select(DarfPaymentRow)
            .where(DarfPaymentRow.user_id == user_id)
            .order_by(DarfPaymentRow.period)
        ).all()
        return {row.period: row for row in rows}

    def save_payment(
        self,
        user_id: uuid.UUID,
        period: date,
        *,
        paid_on: date,
        principal: Decimal,
        fine: Decimal,
        interest: Decimal,
    ) -> None:
        """Grava ou troca o pagamento do mês (upsert por pessoa e mês)."""
        values = {"paid_on": paid_on, "principal": principal, "fine": fine, "interest": interest}
        statement = insert(DarfPaymentRow).values(user_id=user_id, period=period, **values)
        self._session.execute(
            statement.on_conflict_do_update(
                index_elements=["user_id", "period"],
                set_={**values, "updated_at": func.now()},
            )
        )

    def delete_payment(self, user_id: uuid.UUID, period: date) -> bool:
        result = self._session.execute(
            delete(DarfPaymentRow).where(
                DarfPaymentRow.user_id == user_id, DarfPaymentRow.period == period
            )
        )
        return bool(result.rowcount)  # type: ignore[attr-defined]  # CursorResult
