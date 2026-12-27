"""Previdência privada e datas do ano (casos previdencia-001 e datas-001).

- `GET /pension`: os planos da carteira principal (a declaração é dela, ADR 0009), os
  aportes do ano em PGBL e as faixas da tabela regressiva. Sem plano, vem a lista vazia.
- `POST /pension/deduction`: quanto do PGBL ainda abate, para o rendimento tributável
  informado. Vai no corpo, e não no endereço, para não ficar em log; não grava nada.
- `GET /tax/year-dates`: informes, declaração e o último dia do PGBL. Nada da pessoa.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from carteira.adapters.persistence.repositories import HoldingRepository
from carteira.api.deps import CurrentUserId, Today, main_holdings, require_web_client
from carteira.api.formatting import cents, money_out, plain
from carteira.application import pension as cases
from carteira.domain.tax.pension import DEDUCTION_LIMIT, REGRESSIVE_BRACKETS, DeductionRoom
from carteira.domain.tax.rules import LegalSource, in_force
from carteira.domain.tax.year_calendar import SOURCES, ReturnWindow, year_dates

DISCLAIMER = "Confira com um contador; regras podem mudar."

router = APIRouter(tags=["pension"], dependencies=[Depends(require_web_client)])
Holdings = Annotated[HoldingRepository, Depends(main_holdings)]


class SourceOut(BaseModel):
    citation: str
    url: str


class BracketOut(BaseModel):
    pct: str
    amount: str


class NextDropOut(BaseModel):
    date: date
    pct: str
    amount: str


class PlanOut(BaseModel):
    id: uuid.UUID
    name: str
    plan: str
    regime: str | None
    current_value: str
    contributed: str
    contributed_year: str
    brackets: list[BracketOut] | None
    next_drop: NextDropOut | None


class PensionOut(BaseModel):
    year: int
    deduction_pct: str
    last_day: date
    pgbl_year: str
    plans: list[PlanOut]
    sources: list[SourceOut]
    disclaimer: str


class DeductionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    taxable_income: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class DeductionOut(BaseModel):
    limit: str
    contributed: str
    room: str
    excess: str


class WindowOut(BaseModel):
    year: int
    start: date
    end: date


class YearDatesOut(BaseModel):
    statements_due: date
    return_year: int
    window: WindowOut | None
    previous: WindowOut | None
    pension_last_day: date
    sources: list[SourceOut]


def _sources(found: tuple[LegalSource, ...]) -> list[SourceOut]:
    return [SourceOut(citation=s.citation, url=s.url) for s in found]


def _pct(rate: Decimal) -> str:
    return plain(rate * 100)


def _plan_out(item: cases.PlanView) -> PlanOut:
    view, drop = item.holding, item.next_drop
    return PlanOut(
        id=view.id,
        name=view.name,
        plan=item.plan.value,
        regime=None if view.pension_regime is None else view.pension_regime.value,
        current_value=money_out(view.summary.current_value),
        contributed=cents(item.contributed),
        contributed_year=cents(item.contributed_year),
        brackets=(
            None
            if item.brackets is None
            else [BracketOut(pct=_pct(b.rate), amount=cents(b.amount)) for b in item.brackets]
        ),
        next_drop=(
            None
            if drop is None
            else NextDropOut(date=drop.day, pct=_pct(drop.rate), amount=cents(drop.amount))
        ),
    )


@router.get("/pension")
def pension(user_id: CurrentUserId, repo: Holdings, today: Today) -> PensionOut:
    plans = cases.list_plans(repo, user_id, today)
    rules = (DEDUCTION_LIMIT, REGRESSIVE_BRACKETS)
    return PensionOut(
        year=today.year,
        deduction_pct=_pct(in_force(DEDUCTION_LIMIT, today)),
        last_day=year_dates(today).pension_last_day,
        pgbl_year=cents(cases.pgbl_of_year(plans)),
        plans=[_plan_out(plan) for plan in plans],
        sources=[s for rule in rules for v in rule if v.covers(today) for s in _sources(v.sources)],
        disclaimer=DISCLAIMER,
    )


@router.post("/pension/deduction")
def deduction(
    body: DeductionIn, user_id: CurrentUserId, repo: Holdings, today: Today, response: Response
) -> DeductionOut:
    response.headers["Cache-Control"] = "no-store"
    found: DeductionRoom = cases.room_left(repo, user_id, body.taxable_income, today)
    return DeductionOut(
        limit=cents(found.limit),
        contributed=cents(found.contributed),
        room=cents(found.room),
        excess=cents(found.excess),
    )


def _window(found: ReturnWindow | None) -> WindowOut | None:
    return None if found is None else WindowOut(year=found.year, start=found.start, end=found.end)


@router.get("/tax/year-dates")
def dates(user_id: CurrentUserId, today: Today) -> YearDatesOut:
    found = year_dates(today)
    return YearDatesOut(
        statements_due=found.statements_due,
        return_year=found.return_year,
        window=_window(found.window),
        previous=_window(found.previous),
        pension_last_day=found.pension_last_day,
        sources=_sources(SOURCES),
    )
