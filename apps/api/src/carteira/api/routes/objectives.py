"""Objetivos com nome e prazo (viagem, carro, entrada do imóvel), em reais.

O progresso é calculado na tela: o saldo da conta ou da caixinha ligada, o valor informado, ou o
número do app que a meta segue (`follows`): o valor de um ativo, a renda fixa e outros, ou o
gasto médio de uma categoria, em que o alvo é um limite.
Sempre da pessoa da sessão; objetivo, conta, caixinha ou categoria de outra pessoa = 404.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.models import ObjectiveRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    HoldingRepository,
    LedgerRepository,
    ReserveRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    audit,
    person_ledger,
    require_web_client,
    reserve,
)
from carteira.application.holdings import HoldingView, clean_text, list_holdings, looks_like_account
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency

router = APIRouter(
    prefix="/objectives", tags=["objetivos"], dependencies=[Depends(require_web_client)]
)
Objectives = Annotated[ReserveRepository, Depends(reserve)]
Ledger = Annotated[LedgerRepository, Depends(person_ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]

MAX_OBJECTIVES = 30
MAX_NAME = 60
Follows = Literal["asset", "fixed_income", "spending"]
_TICKER = r"^[A-Za-z0-9][A-Za-z0-9.\-]{0,11}$"
_NOT_FOUND = "Objetivo não encontrado."
# Só dígitos ASCII: `\d` aceitaria outros alfabetos e a data estouraria em 500.
_MONTH = r"^20[0-9]{2}-(0[1-9]|1[0-2])$"


class ObjectiveIn(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME)
    target: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    saved: Decimal = Field(default=Decimal(0), ge=0, max_digits=15, decimal_places=2)
    target_month: str | None = Field(default=None, pattern=_MONTH)
    account_id: uuid.UUID | None = None
    holding_id: uuid.UUID | None = None  # uma caixinha
    follows: Follows | None = None
    ticker: str | None = Field(default=None, pattern=_TICKER)  # só com `asset`
    category_id: uuid.UUID | None = None  # só com `spending`


class ObjectiveOut(BaseModel):
    id: uuid.UUID
    name: str
    target: str
    saved: str
    target_month: str | None
    account_id: uuid.UUID | None
    holding_id: uuid.UUID | None
    box: str | None  # o nome da caixinha; com ela, `saved` é o saldo dela
    follows: Follows | None
    ticker: str | None
    # Nula em `spending` = a categoria foi apagada.
    category_id: uuid.UUID | None


class CreatedOut(BaseModel):
    id: uuid.UUID


def _check_follows(body: ObjectiveIn, user_id: uuid.UUID, repo: ReserveRepository) -> None:
    """A meta segue uma coisa só, com o ativo ou a categoria que ela pede."""
    wrong = None
    if body.follows is not None and (body.account_id or body.holding_id):
        wrong = "A meta acompanha uma coisa só."
    elif (body.ticker is not None) != (body.follows == "asset"):
        wrong = "Diga o código do ativo só na meta de um ativo."
    elif (body.category_id is not None) != (body.follows == "spending"):
        wrong = "Escolha a categoria só na meta de gasto."
    if wrong is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, wrong)
    if body.category_id is not None and not repo.is_expense_category(user_id, body.category_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Categoria de gasto não encontrada.")


def _values(body: ObjectiveIn, user_id: uuid.UUID, repo: ReserveRepository) -> dict[str, object]:
    try:
        name = clean_text(body.name, "Nome", MAX_NAME)
    except InvalidTransactionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if not name or looks_like_account(name):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Dê um nome ao objetivo, sem número de conta, agência ou CPF.",
        )
    if body.account_id is not None:
        account = repo.finance_account(user_id, body.account_id)
        if account is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Conta não encontrada.")
        if account.currency != Currency.BRL.value or account.kind == "credit_card":
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Dá para acompanhar só uma conta em reais que não seja cartão.",
            )
    if body.holding_id is not None:
        if body.account_id is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "O objetivo acompanha uma conta ou uma caixinha, não as duas.",
            )
        if repo.box(user_id, body.holding_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Caixinha não encontrada.")
    _check_follows(body, user_id, repo)
    month = None if body.target_month is None else date.fromisoformat(f"{body.target_month}-01")
    return {
        "name": name,
        "target": body.target,
        "saved": body.saved,
        "target_month": month,
        "account_id": body.account_id,
        "holding_id": body.holding_id,
        "follows": body.follows,
        "ticker": None if body.ticker is None else body.ticker.upper(),
        "category_id": body.category_id,
    }


def _row(repo: ReserveRepository, user_id: uuid.UUID, raw: str) -> ObjectiveRow:
    try:
        objective_id = uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    row = repo.objective(user_id, objective_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    return row


def _saved(row: ObjectiveRow, box: HoldingView | None) -> Decimal:
    return row.saved if box is None else box.summary.current_value.amount


@router.get("")
def list_objectives(user_id: CurrentUserId, repo: Objectives, db: DbSession) -> list[ObjectiveOut]:
    rows = repo.objectives(user_id)
    # Em qualquer carteira da pessoa; só lê os investimentos se algum objetivo usa caixinha.
    boxes = (
        {view.id: view for view in list_holdings(HoldingRepository(db, None), user_id)}
        if any(row.holding_id for row in rows)
        else {}
    )
    linked = {row.id: boxes[row.holding_id] for row in rows if row.holding_id in boxes}
    return [
        ObjectiveOut(
            id=row.id,
            name=row.name,
            target=f"{row.target:.2f}",
            saved=f"{_saved(row, linked.get(row.id)):.2f}",
            target_month=None if row.target_month is None else row.target_month.isoformat()[:7],
            account_id=row.account_id,
            holding_id=row.holding_id,
            box=linked[row.id].name if row.id in linked else None,
            follows=row.follows,
            ticker=row.ticker,
            category_id=row.category_id,
        )
        for row in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_objective(
    body: ObjectiveIn, user_id: CurrentUserId, repo: Objectives, lock: Ledger, audit_repo: Audit
) -> CreatedOut:
    lock.lock_user(user_id)  # a contagem do limite não corre com outro pedido
    if repo.count_objectives(user_id) >= MAX_OBJECTIVES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Até {MAX_OBJECTIVES} objetivos."
        )
    row = ObjectiveRow(user_id=user_id, **_values(body, user_id, repo))
    created = repo.add_objective(row)
    audit_repo.record(user_id, "objective.saved", "objetivo salvo")  # sem nome nem valor
    return CreatedOut(id=created)


@router.put("/{objective_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_objective(
    *,
    objective_id: str,
    body: ObjectiveIn,
    user_id: CurrentUserId,
    repo: Objectives,
    lock: Ledger,
    audit_repo: Audit,
) -> Response:
    lock.lock_user(user_id)  # não corre com a exclusão do mesmo objetivo
    row = _row(repo, user_id, objective_id)
    for key, value in _values(body, user_id, repo).items():
        setattr(row, key, value)
    audit_repo.record(user_id, "objective.saved", "objetivo salvo")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{objective_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_objective(
    objective_id: str, user_id: CurrentUserId, repo: Objectives, lock: Ledger, audit_repo: Audit
) -> Response:
    lock.lock_user(user_id)
    repo.delete_objective(user_id, _row(repo, user_id, objective_id).id)
    audit_repo.record(user_id, "objective.deleted", "objetivo apagado")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
