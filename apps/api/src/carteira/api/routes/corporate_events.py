"""Eventos da B3: desdobro, grupamento, bonificação e subscrição.

Sempre do usuário da sessão. Evento de outra pessoa (ou id inválido) = 404. Excluir um
evento importado deixa a chave lembrada (importar de novo não o traz); editar e informar o
custo por ação valem também para os importados.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    CorporateEventRepository,
    LedgerRepository,
)
from carteira.api.deps import CurrentUserId, audit, events, ledger, require_web_client
from carteira.api.formatting import plain
from carteira.application import corporate_events as cases
from carteira.domain.errors import DomainError
from carteira.domain.ledger import CorporateEvent, CorporateEventKind
from carteira.domain.money import Currency, Money

router = APIRouter(prefix="/corporate-events", tags=["eventos"])
Events = Annotated[CorporateEventRepository, Depends(events)]
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
_NOT_FOUND = "Evento não encontrado."


class EventIn(BaseModel):
    event_date: date
    ticker: str = Field(min_length=1, max_length=12)
    kind: Literal["split", "reverse_split", "bonus", "subscription"]
    quantity: Decimal = Field(gt=0, max_digits=28, decimal_places=10)
    currency: Literal["BRL", "USD"] = "BRL"
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=8)

    def to_event(self) -> CorporateEvent:
        currency = Currency(self.currency)
        return CorporateEvent(
            event_date=self.event_date,
            ticker=self.ticker,
            kind=CorporateEventKind(self.kind),
            quantity=self.quantity,
            currency=currency,
            unit_cost=None if self.unit_cost is None else Money(self.unit_cost, currency),
        )


class CostIn(BaseModel):
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=8)


class EventOut(BaseModel):
    id: uuid.UUID
    event_date: date
    ticker: str
    kind: str
    quantity: str
    currency: str
    unit_cost: str | None
    cost_pending: bool
    manual: bool
    import_file_name: str | None
    created_at: datetime


class CreatedOut(BaseModel):
    id: uuid.UUID


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None


@router.get("")
def list_events(user_id: CurrentUserId, repo: Events, ledger_repo: Ledger) -> list[EventOut]:
    return [
        EventOut(
            id=view.id,
            event_date=view.event.event_date,
            ticker=view.event.ticker,
            kind=view.event.kind.value,
            quantity=plain(view.event.quantity),
            currency=view.event.currency.value,
            unit_cost=None if view.event.unit_cost is None else plain(view.event.unit_cost.amount),
            cost_pending=view.event.cost_pending,
            manual=view.import_id is None,
            import_file_name=view.import_file_name,
            created_at=view.created_at,
        )
        for view in cases.list_events(ledger_repo, repo, user_id)
    ]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_event(
    body: EventIn, user_id: CurrentUserId, repo: Events, ledger_repo: Ledger, audit_repo: Audit
) -> CreatedOut:
    try:
        event_id = cases.create_event(ledger_repo, repo, audit_repo, user_id, body.to_event())
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return CreatedOut(id=event_id)


@router.put("/{event_id}", dependencies=[Depends(require_web_client)])
def update_event(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    event_id: str,
    body: EventIn,
    user_id: CurrentUserId,
    repo: Events,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> CreatedOut:
    """Corrige um evento (manual ou do extrato); o id não muda."""
    parsed = _parse_id(event_id)
    try:
        cases.update_event(ledger_repo, repo, audit_repo, user_id, parsed, body.to_event())
    except cases.EventNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return CreatedOut(id=parsed)


@router.put(
    "/{event_id}/cost",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def set_cost(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    event_id: str,
    body: CostIn,
    user_id: CurrentUserId,
    repo: Events,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> Response:
    parsed = _parse_id(event_id)
    row = repo.get(user_id, parsed)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    cost = None if body.unit_cost is None else Money(body.unit_cost, Currency(row.currency))
    try:
        cases.set_unit_cost(ledger_repo, repo, audit_repo, user_id, parsed, cost)
    except cases.EventNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_event(
    event_id: str, user_id: CurrentUserId, repo: Events, ledger_repo: Ledger, audit_repo: Audit
) -> Response:
    try:
        cases.delete_event(ledger_repo, repo, audit_repo, user_id, _parse_id(event_id))
    except cases.EventNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except cases.EventInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DomainError as exc:  # teto de exclusões lembradas por pessoa
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
