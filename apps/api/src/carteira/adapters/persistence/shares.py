"""Acessos de leitura entre contas (ADR 0018).

Toda consulta tem um lado conferido contra a sessão: `user_id` (quem deu o acesso) ou
`viewer_id` (quem recebeu). Nenhuma devolve um acesso a quem não está nele.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import InstrumentedAttribute, Session

from carteira.adapters.persistence.models import PortfolioRow, PortfolioShareRow, UserRow


@dataclass(frozen=True, slots=True)
class ShareEntry:
    row: PortfolioShareRow
    portfolio_name: str
    email: str  # o da outra ponta: de quem vê (acesso dado) ou do dono (recebido)


class ShareRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def given(self, user_id: uuid.UUID) -> list[ShareEntry]:
        query = self._joined(PortfolioShareRow.viewer_id).where(
            PortfolioShareRow.user_id == user_id
        )
        return self._entries(query)

    def received(self, viewer_id: uuid.UUID) -> list[ShareEntry]:
        query = self._joined(PortfolioShareRow.user_id).where(
            PortfolioShareRow.viewer_id == viewer_id
        )
        return self._entries(query)

    def received_one(self, viewer_id: uuid.UUID, share_id: uuid.UUID) -> ShareEntry | None:
        query = self._joined(PortfolioShareRow.user_id).where(
            PortfolioShareRow.viewer_id == viewer_id, PortfolioShareRow.id == share_id
        )
        return next(iter(self._entries(query)), None)

    def involving(self, person_id: uuid.UUID, share_id: uuid.UUID) -> PortfolioShareRow | None:
        """O acesso, se a pessoa for uma das duas pontas."""
        return self._session.scalar(
            select(PortfolioShareRow).where(
                PortfolioShareRow.id == share_id,
                or_(
                    PortfolioShareRow.user_id == person_id,
                    PortfolioShareRow.viewer_id == person_id,
                ),
            )
        )

    def count_given(self, user_id: uuid.UUID) -> int:
        return (
            self._session.scalar(
                select(func.count())
                .select_from(PortfolioShareRow)
                .where(PortfolioShareRow.user_id == user_id)
            )
            or 0
        )

    def exists(self, user_id: uuid.UUID, portfolio_id: uuid.UUID, viewer_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            select(PortfolioShareRow.id).where(
                PortfolioShareRow.user_id == user_id,
                PortfolioShareRow.portfolio_id == portfolio_id,
                PortfolioShareRow.viewer_id == viewer_id,
            )
        )
        return found is not None

    def add(
        self,
        user_id: uuid.UUID,
        portfolio_id: uuid.UUID,
        viewer_id: uuid.UUID,
        *,
        allow_quotes: bool,
        allow_finance: bool,
        allow_report: bool,
    ) -> PortfolioShareRow:
        row = PortfolioShareRow(
            user_id=user_id,
            portfolio_id=portfolio_id,
            viewer_id=viewer_id,
            allow_quotes=allow_quotes,
            allow_finance=allow_finance,
            allow_report=allow_report,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def delete(self, row: PortfolioShareRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def mark_viewed(self, viewer_id: uuid.UUID, share_id: uuid.UUID, now: datetime) -> None:
        self._session.execute(
            update(PortfolioShareRow)
            .where(PortfolioShareRow.id == share_id, PortfolioShareRow.viewer_id == viewer_id)
            .values(last_viewed_at=now)
        )

    @staticmethod
    def _joined(
        other_end: InstrumentedAttribute[uuid.UUID],
    ) -> Select[PortfolioShareRow, str, str]:
        return (
            select(PortfolioShareRow, PortfolioRow.name, UserRow.email)
            .join(PortfolioRow, PortfolioRow.id == PortfolioShareRow.portfolio_id)
            .join(UserRow, UserRow.id == other_end)
            .order_by(PortfolioShareRow.created_at, PortfolioShareRow.id)
        )

    def _entries(self, query: Select[PortfolioShareRow, str, str]) -> list[ShareEntry]:
        rows = self._session.execute(query).all()
        return [ShareEntry(row, name, email) for row, name, email in rows]
