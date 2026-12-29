"""Diário de decisões (nasceu como "Por que comprei"), sempre da pessoa da sessão.

- `GET`/`POST /purchase-reasons`: as decisões, da mais nova para a mais antiga; com `wait_days`,
  fica em espera.
- `POST /purchase-reasons/{id}/decide`: fim da espera (fez ou desistiu).
- `POST /purchase-reasons/{id}/review`: como se saiu e o que ensinou.
- `POST /purchase-reasons/{id}/reread`: "Já reli"; o lembrete volta em seis meses.
- `DELETE /purchase-reasons/{id}`.

Motivo de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.models import PurchaseReasonRow
from carteira.adapters.persistence.reasons import PurchaseReasonRepository
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    Today,
    audit,
    ledger,
    require_web_client,
)
from carteira.application import purchase_reasons as cases
from carteira.application.allocation import AssetNotFoundError
from carteira.domain.errors import DomainError

router = APIRouter(
    prefix="/purchase-reasons",
    tags=["cadastro dos ativos"],
    dependencies=[Depends(require_web_client)],
)


def _context(
    db: DbSession,
    user_id: CurrentUserId,
    repo: Annotated[LedgerRepository, Depends(ledger)],
    audit_repo: Annotated[AuditRepository, Depends(audit)],
) -> cases.Reasons:
    return cases.Reasons(PurchaseReasonRepository(db), repo, audit_repo, user_id)


Context = Annotated[cases.Reasons, Depends(_context)]


class ReasonIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=20)
    bought_on: date = Field(ge=date(1971, 1, 1))
    reason: str = Field(min_length=1, max_length=cases.MAX_REASON * 2)
    action: Literal["buy", "sell", "hold"] = "buy"
    exit_rule: str | None = Field(default=None, max_length=cases.MAX_EXIT_RULE * 2)
    wait_days: int | None = Field(default=None, ge=1, le=90)


class DecideIn(BaseModel):
    done: bool


class ReviewIn(BaseModel):
    verdict: Literal["right", "partly", "wrong"]
    lesson: str | None = Field(default=None, max_length=cases.MAX_REASON * 2)


class ReasonOut(BaseModel):
    id: uuid.UUID
    ticker: str
    bought_on: date
    reason: str
    reread_on: date
    action: str
    state: str
    wait_until: date | None
    exit_rule: str | None
    verdict: str | None
    lesson: str | None
    reviewed_on: date | None


def _out(row: PurchaseReasonRow) -> ReasonOut:
    return ReasonOut(
        id=row.id,
        ticker=row.ticker,
        bought_on=row.bought_on,
        reason=row.reason,
        reread_on=row.reread_on,
        action=row.action,
        state=row.state,
        wait_until=row.wait_until,
        exit_rule=row.exit_rule,
        verdict=row.verdict,
        lesson=row.lesson,
        reviewed_on=row.reviewed_on,
    )


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except (AssetNotFoundError, cases.ReasonNotFoundError) as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("")
def list_reasons(ctx: Context) -> list[ReasonOut]:
    return [_out(row) for row in cases.list_reasons(ctx)]


@router.post("", status_code=status.HTTP_201_CREATED)
def add_reason(body: ReasonIn, ctx: Context, today: Today) -> ReasonOut:
    with _errors():
        return _out(cases.add_reason(ctx, cases.NewDecision(**body.model_dump()), today))


@router.post("/{reason_id}/decide")
def decide(reason_id: uuid.UUID, body: DecideIn, ctx: Context, today: Today) -> ReasonOut:
    with _errors():
        return _out(cases.decide(ctx, reason_id, done=body.done, today=today))


@router.post("/{reason_id}/review")
def review(reason_id: uuid.UUID, body: ReviewIn, ctx: Context, today: Today) -> ReasonOut:
    with _errors():
        return _out(cases.review(ctx, reason_id, body.verdict, body.lesson, today))


@router.post("/{reason_id}/reread")
def mark_reread(reason_id: uuid.UUID, ctx: Context, today: Today) -> ReasonOut:
    with _errors():
        return _out(cases.mark_reread(ctx, reason_id, today))


@router.delete("/{reason_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_reason(reason_id: uuid.UUID, ctx: Context) -> Response:
    with _errors():
        cases.delete_reason(ctx, reason_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
