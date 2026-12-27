"""Eventos da B3 e direitos de subscrição."""

import uuid
from collections.abc import Iterable, Sequence

from sqlalchemy import (
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert

from carteira.adapters.persistence.models import (
    CorporateEventRow,
    SubscriptionRightRow,
)
from carteira.adapters.persistence.repositories.base import (
    INSERT_BATCH_SIZE,
    _PortfolioScoped,
    to_rights_move,
)
from carteira.domain.ledger import (
    CorporateEvent,
)
from carteira.domain.portfolio.rights import RightsMove


class CorporateEventRepository(_PortfolioScoped):
    """Desdobros, grupamentos, bonificações e subscrições de um usuário."""

    def list_rows(
        self, user_id: uuid.UUID, *, ticker: str | None = None
    ) -> Sequence[CorporateEventRow]:
        query = (
            select(CorporateEventRow)
            .where(self._owned(CorporateEventRow, user_id))
            .order_by(CorporateEventRow.event_date.desc(), CorporateEventRow.created_at.desc())
        )
        if ticker is not None:
            query = query.where(CorporateEventRow.ticker == ticker)
        return self._session.scalars(query).all()

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(CorporateEventRow)
                .where(CorporateEventRow.user_id == user_id)
            )
            or 0
        )

    def existing_keys(self, user_id: uuid.UUID, keys: Iterable[str]) -> set[str]:
        """Chaves já gravadas ou que a pessoa excluiu: importar de novo não as traz."""
        return self._saved_keys(CorporateEventRow, user_id, keys, excluded="event")

    def exclude_event(self, user_id: uuid.UUID, row: CorporateEventRow) -> None:
        """Exclui um evento do arquivo e lembra a chave: importar de novo não o traz."""
        self._exclude(user_id, "event", row.dedupe_key)
        self.delete(user_id, row.id)

    def add_events(
        self,
        user_id: uuid.UUID,
        import_id: uuid.UUID | None,
        events: Sequence[tuple[CorporateEvent, str]],
    ) -> list[uuid.UUID]:
        """Insere ignorando chaves já existentes (idempotente). Devolve os ids novos."""
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "event_date": event.event_date,
                "ticker": event.ticker,
                "kind": event.kind.value,
                "quantity": event.quantity,
                "unit_cost": None if event.unit_cost is None else event.unit_cost.amount,
                "currency": event.currency.value,
                "dedupe_key": key,
            }
            for event, key in events
        ]
        inserted: list[uuid.UUID] = []
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(CorporateEventRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(CorporateEventRow.id)
            )
            inserted.extend(self._session.scalars(statement).all())
        return inserted

    def get(self, user_id: uuid.UUID, event_id: uuid.UUID) -> CorporateEventRow | None:
        return self._session.scalar(
            select(CorporateEventRow).where(
                self._owned(CorporateEventRow, user_id), CorporateEventRow.id == event_id
            )
        )

    def edit(
        self, row: CorporateEventRow, event: CorporateEvent, *, ticker: str, key: str | None
    ) -> None:
        """Corrige o evento no lugar (mesmo id e mesma importação). `ticker` é o código
        original da linha (troca de código: `reapply_aliases` depois). Chave `None` = a do
        arquivo fica, então reimportar acha a linha e não traz a versão do arquivo de volta;
        no manual vem a chave dos campos novos."""
        row.event_date = event.event_date
        row.ticker = ticker
        row.ticker_before = None
        row.kind = event.kind.value
        row.quantity = event.quantity
        row.currency = event.currency.value
        row.unit_cost = None if event.unit_cost is None else event.unit_cost.amount
        if key is not None:
            row.dedupe_key = key

    @staticmethod
    def confirm(row: CorporateEventRow, import_id: uuid.UUID) -> None:
        """O extrato trouxe um evento que a pessoa lançou: a linha passa a ser do arquivo, e
        excluir, editar e importar de novo valem como nas outras dele. `typed_quantity`
        guarda o que ela lançou (ver `give_back`)."""
        row.typed_quantity = row.quantity
        row.import_id = import_id

    def confirmed_by(self, user_id: uuid.UUID, import_id: uuid.UUID) -> Sequence[CorporateEventRow]:
        """Eventos lançados à mão que esta importação confirmou."""
        return self._session.scalars(
            select(CorporateEventRow).where(
                self._owned(CorporateEventRow, user_id),
                CorporateEventRow.import_id == import_id,
                CorporateEventRow.typed_quantity.is_not(None),
            )
        ).all()

    def give_back(
        self, row: CorporateEventRow, event: CorporateEvent, *, ticker: str, key: str
    ) -> None:
        """Desfeita a importação, o evento volta a ser só da pessoa."""
        row.import_id = None
        row.typed_quantity = None
        self.edit(row, event, ticker=ticker, key=key)

    def delete(self, user_id: uuid.UUID, event_id: uuid.UUID) -> None:
        self._session.execute(
            delete(CorporateEventRow).where(
                self._owned(CorporateEventRow, user_id), CorporateEventRow.id == event_id
            )
        )


class SubscriptionRightsRepository(_PortfolioScoped):
    """Movimentos de direitos e recibos de subscrição (ADR 0030), fora do ledger."""

    def list_moves(self, user_id: uuid.UUID) -> list[RightsMove]:
        return [to_rights_move(row) for row in self.list_rows(user_id)]

    def list_rows(self, user_id: uuid.UUID) -> Sequence[SubscriptionRightRow]:
        return self._session.scalars(
            select(SubscriptionRightRow)
            .where(self._owned(SubscriptionRightRow, user_id))
            .order_by(
                SubscriptionRightRow.move_date,
                SubscriptionRightRow.created_at,
                SubscriptionRightRow.id,
            )
        ).all()

    def count(self, user_id: uuid.UUID) -> int:
        """Para o teto (`application/limits.py`): conta a pessoa inteira, todas as carteiras."""
        return (
            self._session.scalar(
                select(func.count())
                .select_from(SubscriptionRightRow)
                .where(SubscriptionRightRow.user_id == user_id)
            )
            or 0
        )

    def existing_keys(self, user_id: uuid.UUID, keys: Sequence[str]) -> set[str]:
        """Das chaves pedidas, as que já estão nesta carteira (em lotes)."""
        return self._saved_keys(SubscriptionRightRow, user_id, keys)

    def add(
        self, user_id: uuid.UUID, import_id: uuid.UUID, moves: Sequence[tuple[RightsMove, str]]
    ) -> int:
        """(movimento, chave); ignora chaves que já existem nesta carteira. Devolve os novos."""
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "portfolio_id": self._target,
                "import_id": import_id,
                "move_date": move.day,
                "ticker": move.ticker,
                "kind": move.kind.value,
                "quantity": move.quantity,
                "unit_price": None if move.unit_price is None else move.unit_price.amount,
                "dedupe_key": key,
            }
            for move, key in moves
        ]
        inserted = 0
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            statement = (
                insert(SubscriptionRightRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["portfolio_id", "dedupe_key"])
                .returning(SubscriptionRightRow.id)
            )
            inserted += len(self._session.scalars(statement).all())
        return inserted
