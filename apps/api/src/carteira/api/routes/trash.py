"""Lixeira de 30 dias (ideia K4), sempre da pessoa da sessão.

- `GET /trash`: o que foi apagado, do mais recente ao mais antigo.
- `POST /trash/{id}/restore`: põe de volta, com as mesmas conferências de lançar.
- `DELETE /trash/{id}` e `DELETE /trash`: apaga de vez um item ou todos.

Item de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.adapters.persistence.trash import TrashRepository
from carteira.api.deps import DbSession, require_web_client
from carteira.api.routes.finance import Fin
from carteira.application import trash as cases
from carteira.domain.errors import DomainError

router = APIRouter(prefix="/trash", tags=["conta"], dependencies=[Depends(require_web_client)])
_NO_CONTENT = status.HTTP_204_NO_CONTENT


def _context(db: DbSession, fin: Fin) -> cases.Trash:
    return cases.Trash(TrashRepository(db), fin, lambda portfolio: LedgerRepository(db, portfolio))


Context = Annotated[cases.Trash, Depends(_context)]


class TrashOut(BaseModel):
    id: uuid.UUID
    kind: Literal["trade", "income", "holding", "transaction"]
    name: str
    side: str | None
    on_date: date | None
    amount: str | None
    currency: str | None
    count: int
    deleted_at: datetime
    until: datetime


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except cases.TrashNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


@router.get("")
def list_trash(ctx: Context) -> list[TrashOut]:
    return [
        TrashOut(
            id=item.id,
            kind=item.kind,
            name=item.name,
            side=item.side,
            on_date=item.on_date,
            amount=None if item.amount is None else f"{item.amount:.2f}",
            currency=item.currency,
            count=item.count,
            deleted_at=item.deleted_at,
            until=item.until,
        )
        for item in cases.list_trash(ctx, datetime.now(UTC))
    ]


@router.post("/{item_id}/restore", status_code=_NO_CONTENT)
def restore(item_id: uuid.UUID, ctx: Context) -> Response:
    with _errors():
        cases.put_back(ctx, item_id, datetime.now(UTC))
    return Response(status_code=_NO_CONTENT)


@router.delete("/{item_id}", status_code=_NO_CONTENT)
def forget(item_id: uuid.UUID, ctx: Context) -> Response:
    with _errors():
        cases.forget(ctx, item_id)
    return Response(status_code=_NO_CONTENT)


@router.delete("", status_code=_NO_CONTENT)
def empty(ctx: Context) -> Response:
    cases.empty(ctx)
    return Response(status_code=_NO_CONTENT)
