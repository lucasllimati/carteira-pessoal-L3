"""Cenários guardados do simulador: um nome e os campos que a pessoa preencheu.

Só as premissas ficam gravadas; o resultado é sempre calculado de novo na tela. Sempre da
pessoa da sessão; cenário de outra pessoa = 404.
"""

import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field

from carteira.adapters.persistence.models import SimulatorScenarioRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    ReserveRepository,
)
from carteira.api.deps import CurrentUserId, audit, person_ledger, require_web_client, reserve
from carteira.application.holdings import clean_text, looks_like_account
from carteira.domain.errors import InvalidTransactionError

router = APIRouter(
    prefix="/simulator-scenarios", tags=["simulador"], dependencies=[Depends(require_web_client)]
)
Repo = Annotated[ReserveRepository, Depends(reserve)]
Ledger = Annotated[LedgerRepository, Depends(person_ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]

MAX_SCENARIOS = 20
MAX_NAME = 60
MAX_ONE_OFFS = 10
MAX_YEARS = 50
_NOT_FOUND = "Cenário não encontrado."

Money = Annotated[Decimal, Field(ge=0, le=Decimal(10) ** 13, max_digits=16, decimal_places=2)]
Percent = Annotated[Decimal, Field(ge=0, le=1000, max_digits=8, decimal_places=4)]
Year = Annotated[int, Field(ge=1, le=MAX_YEARS)]


class OneOff(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["in", "out"]
    year: Year
    amount: Money


class Inputs(BaseModel):
    """Os campos do simulador (`lib/simulator-form.ts`), já como números."""

    model_config = ConfigDict(extra="forbid")

    goal: Literal["amount", "income"]
    start: Money
    monthly: Money
    target: Money
    years: Year
    rate_kind: Literal["yearly", "cdi", "ipca"]
    low: Percent
    base: Percent
    high: Percent
    inflation: Percent
    raise_pct: Percent
    fee: Percent
    tax: Literal["none", "letters", "regressive", "shares"]
    withdraw: Money
    withdraw_year: Year | None = None
    keep_investing: bool
    volatility: Percent
    one_offs: list[OneOff] = Field(max_length=MAX_ONE_OFFS)


class ScenarioIn(BaseModel):
    name: str = Field(min_length=1, max_length=MAX_NAME)
    inputs: Inputs


class ScenarioOut(BaseModel):
    id: uuid.UUID
    name: str
    inputs: Inputs


class CreatedOut(BaseModel):
    id: uuid.UUID


def _name(raw: str) -> str:
    try:
        name = clean_text(raw, "Nome", MAX_NAME)
    except InvalidTransactionError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if not name or looks_like_account(name):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Dê um nome ao cenário, sem número de conta, agência ou CPF.",
        )
    return name


def _row(repo: ReserveRepository, user_id: uuid.UUID, raw: str) -> SimulatorScenarioRow:
    try:
        scenario_id = uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    row = repo.scenario(user_id, scenario_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    return row


@router.get("")
def list_scenarios(user_id: CurrentUserId, repo: Repo) -> list[ScenarioOut]:
    return [
        ScenarioOut(id=row.id, name=row.name, inputs=Inputs.model_validate(row.inputs))
        for row in repo.scenarios(user_id)
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_scenario(
    body: ScenarioIn, user_id: CurrentUserId, repo: Repo, lock: Ledger, audit_repo: Audit
) -> CreatedOut:
    lock.lock_user(user_id)  # a contagem do limite não corre com outro pedido
    if len(repo.scenarios(user_id)) >= MAX_SCENARIOS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Até {MAX_SCENARIOS} cenários. Apague um para guardar outro.",
        )
    row = SimulatorScenarioRow(
        user_id=user_id, name=_name(body.name), inputs=body.inputs.model_dump(mode="json")
    )
    created = repo.add_scenario(row)
    audit_repo.record(user_id, "scenario.saved", "cenário do simulador salvo")
    return CreatedOut(id=created)


@router.put("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_scenario(
    *,
    scenario_id: str,
    body: ScenarioIn,
    user_id: CurrentUserId,
    repo: Repo,
    lock: Ledger,
    audit_repo: Audit,
) -> Response:
    lock.lock_user(user_id)  # não corre com a exclusão do mesmo cenário
    row = _row(repo, user_id, scenario_id)
    row.name = _name(body.name)
    row.inputs = body.inputs.model_dump(mode="json")
    audit_repo.record(user_id, "scenario.saved", "cenário do simulador salvo")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{scenario_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_scenario(
    scenario_id: str, user_id: CurrentUserId, repo: Repo, lock: Ledger, audit_repo: Audit
) -> Response:
    lock.lock_user(user_id)
    repo.delete_scenario(_row(repo, user_id, scenario_id))
    audit_repo.record(user_id, "scenario.deleted", "cenário do simulador apagado")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
