"""Saldo do FGTS (ideia K9), sempre da pessoa da sessão e fora do patrimônio.

- `GET /fgts`: o total (o saldo mais novo de cada empregador) e os saldos informados.
- `PUT /fgts`: guarda o saldo de um dia; o mesmo empregador e dia troca o valor.
- `DELETE /fgts/{id}`: saldo de outra pessoa = 404.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.fgts import FgtsRepository
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    Today,
    audit,
    ledger,
    require_web_client,
)
from carteira.application import fgts as cases
from carteira.domain.errors import DomainError

router = APIRouter(prefix="/fgts", tags=["patrimônio"], dependencies=[Depends(require_web_client)])


def _context(
    db: DbSession,
    user_id: CurrentUserId,
    repo: Annotated[LedgerRepository, Depends(ledger)],
    audit_repo: Annotated[AuditRepository, Depends(audit)],
) -> cases.Fgts:
    return cases.Fgts(FgtsRepository(db), repo, audit_repo, user_id)


Context = Annotated[cases.Fgts, Depends(_context)]


class FgtsIn(BaseModel):
    employer: str = Field(min_length=1, max_length=200)
    on_date: date = Field(ge=date(1967, 1, 1))  # o FGTS começou em 1º/01/1967 (Lei 5.107/1966)
    balance: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class FgtsBalanceOut(BaseModel):
    id: uuid.UUID
    employer: str
    on_date: date
    balance: str


class FgtsOut(BaseModel):
    total: str
    balances: list[FgtsBalanceOut]


@router.get("")
def balances(ctx: Context) -> FgtsOut:
    rows = cases.list_balances(ctx)
    return FgtsOut(
        total=f"{cases.total(rows):.2f}",
        balances=[
            FgtsBalanceOut(
                id=row.id, employer=row.employer, on_date=row.on_date, balance=f"{row.balance:.2f}"
            )
            for row in rows
        ],
    )


@router.put("", status_code=status.HTTP_204_NO_CONTENT)
def save(body: FgtsIn, ctx: Context, today: Today) -> Response:
    try:
        cases.save_balance(ctx, body.employer, body.on_date, body.balance, today)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{balance_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(balance_id: uuid.UUID, ctx: Context) -> Response:
    try:
        cases.delete_balance(ctx, balance_id)
    except cases.FgtsNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
