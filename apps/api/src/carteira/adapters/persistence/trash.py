"""Lixeira (`deleted_items`): guarda as linhas apagadas por 30 dias e as põe de volta.

As linhas vão como estavam, em JSON: dinheiro como texto e bytes (já cifrados) em base64. Só as
tabelas de `_MODELS` entram, e só as colunas do modelo voltam. Tudo filtra por `user_id`.
"""

import uuid
from base64 import b64decode, b64encode
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from carteira.adapters.persistence.db import Base
from carteira.adapters.persistence.models import (
    DeletedItemRow,
    FinanceTransactionPartRow,
    FinanceTransactionRow,
    HoldingEntryRow,
    HoldingRow,
    IncomeEventRow,
    TradeRow,
)

MAX_ITEMS = 500  # por pessoa; a mais antiga dá lugar à nova
_MODELS: dict[str, type[Base]] = {
    model.__tablename__: model
    for model in (
        TradeRow,
        IncomeEventRow,
        HoldingRow,
        HoldingEntryRow,
        FinanceTransactionRow,
        FinanceTransactionPartRow,
    )
}


def _plain(value: object) -> object:
    match value:
        case None | bool() | int() | str():
            return value
        case Decimal() | uuid.UUID():
            return str(value)
        case date():
            return value.isoformat()
        case bytes():
            return b64encode(value).decode()
        case list():
            return [_plain(item) for item in value]
    msg = f"unsupported column type: {type(value).__name__}"
    raise TypeError(msg)


def _back(kind: type, value: Any) -> object:  # noqa: ANN401 - o valor vem do JSON
    if value is None or kind in {str, int, bool, list}:
        return value
    if kind is bytes:
        return b64decode(value)
    if kind in {date, datetime}:
        return kind.fromisoformat(value)
    return kind(value)  # Decimal ou UUID, do texto


def dump(row: Base) -> dict[str, Any]:
    columns = type(row).__table__.columns
    return {
        "table": type(row).__tablename__,
        "values": {column.key: _plain(getattr(row, column.key)) for column in columns},
    }


def load(item: dict[str, Any]) -> Base:
    """A linha de volta. Coluna que o modelo não tem mais é ignorada; a nova fica no padrão."""
    model = _MODELS[item["table"]]
    values = item["values"]
    return model(
        **{
            column.key: _back(column.type.python_type, values[column.key])
            for column in model.__table__.columns
            if column.key in values
        }
    )


def keep_deleted(
    session: Session,
    user_id: uuid.UUID,
    portfolio_id: uuid.UUID | None,
    kind: str,
    rows: Sequence[Base],
) -> None:
    """Guarda antes de apagar, na mesma transação."""
    if not rows:
        return
    session.add(
        DeletedItemRow(
            user_id=user_id, portfolio_id=portfolio_id, kind=kind, rows=[dump(row) for row in rows]
        )
    )
    session.flush()
    extra = (
        select(DeletedItemRow.id)
        .where(DeletedItemRow.user_id == user_id)
        .order_by(DeletedItemRow.created_at.desc(), DeletedItemRow.id)
        .offset(MAX_ITEMS)
    )
    session.execute(delete(DeletedItemRow).where(DeletedItemRow.id.in_(extra)))


class TrashRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_for(self, user_id: uuid.UUID) -> Sequence[DeletedItemRow]:
        """Do apagado por último ao mais antigo."""
        return self.session.scalars(
            select(DeletedItemRow)
            .where(DeletedItemRow.user_id == user_id)
            .order_by(DeletedItemRow.created_at.desc(), DeletedItemRow.id)
        ).all()

    def get(self, user_id: uuid.UUID, item_id: uuid.UUID) -> DeletedItemRow | None:
        return self.session.scalar(
            select(DeletedItemRow).where(
                DeletedItemRow.user_id == user_id, DeletedItemRow.id == item_id
            )
        )

    def put_back(self, rows: Sequence[Base]) -> None:
        """Uma tabela por vez, na ordem guardada: o investimento antes dos movimentos."""
        for row in rows:
            self.session.add(row)
            self.session.flush()

    def exists(self, model: type[Any], user_id: uuid.UUID, row_id: uuid.UUID) -> bool:
        query = select(model.id).where(model.user_id == user_id, model.id == row_id)
        return self.session.scalar(query) is not None

    def forget(self, user_id: uuid.UUID, item_id: uuid.UUID) -> bool:
        found = self.session.scalar(
            delete(DeletedItemRow)
            .where(DeletedItemRow.user_id == user_id, DeletedItemRow.id == item_id)
            .returning(DeletedItemRow.id)
        )
        return found is not None

    def empty(self, user_id: uuid.UUID) -> int:
        query = delete(DeletedItemRow).where(DeletedItemRow.user_id == user_id)
        return len(self.session.scalars(query.returning(DeletedItemRow.id)).all())

    def remove_older_than(self, cutoff: datetime) -> int:
        """De todas as pessoas: o prazo da lixeira acabou."""
        query = delete(DeletedItemRow).where(DeletedItemRow.created_at < cutoff)
        return len(self.session.scalars(query.returning(DeletedItemRow.id)).all())
