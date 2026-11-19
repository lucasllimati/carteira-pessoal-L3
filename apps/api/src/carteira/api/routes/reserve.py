"""Reserva de emergência: visão por moeda e meta (custo mensal x meses).

A reserva são os investimentos marcados em `/holdings`; aqui só o resumo e a meta.
"""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    HoldingRepository,
    LedgerRepository,
    ReserveRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    audit,
    holdings,
    ledger,
    require_web_client,
    reserve,
)
from carteira.api.formatting import money_out, pct_out
from carteira.api.routes.holdings import MonthYieldOut, month_yield_out
from carteira.application import reserve as cases
from carteira.domain.errors import DomainError
from carteira.domain.holdings import MAX_RESERVE_MONTHS, ReserveGoal
from carteira.domain.money import Currency, Money

router = APIRouter(prefix="/reserve", tags=["reserva de emergência"])
Holdings = Annotated[HoldingRepository, Depends(holdings)]
Reserve = Annotated[ReserveRepository, Depends(reserve)]
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
CurrencyCode = Literal["BRL", "USD"]


class GoalIn(BaseModel):
    monthly_cost: Decimal = Field(gt=0, max_digits=17, decimal_places=2)
    months: int = Field(ge=1, le=MAX_RESERVE_MONTHS)


class GoalOut(BaseModel):
    monthly_cost: str
    months: int
    target: str


class ReserveOut(BaseModel):
    currency: str
    current_value: str
    deposits: str
    yield_total: str
    yield_12_months: str
    last_known: MonthYieldOut | None
    monthly: list[MonthYieldOut]
    goal: GoalOut | None
    months_covered: str | None
    holdings: int


def reserve_out(view: cases.ReserveView) -> ReserveOut:
    goal = view.goal
    return ReserveOut(
        currency=view.currency.value,
        current_value=money_out(view.current_value),
        deposits=money_out(view.deposits),
        yield_total=money_out(view.yield_total),
        yield_12_months=money_out(view.yield_12_months),
        last_known=None if view.last_known is None else month_yield_out(view.last_known),
        monthly=[month_yield_out(item) for item in view.monthly],
        goal=None
        if goal is None
        else GoalOut(
            monthly_cost=money_out(goal.monthly_cost),
            months=goal.months,
            target=money_out(goal.target),
        ),
        months_covered=pct_out(view.months_covered),
        holdings=view.holdings,
    )


@router.get("")
def overview(
    user_id: CurrentUserId, holding_repo: Holdings, reserve_repo: Reserve, today: Today
) -> list[ReserveOut]:
    return [
        reserve_out(view)
        for view in cases.reserve_overview(holding_repo, reserve_repo, user_id, today)
    ]


@router.put(
    "/goal/{currency}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def set_goal(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    currency: CurrencyCode,
    body: GoalIn,
    user_id: CurrentUserId,
    repo: Ledger,
    reserve_repo: Reserve,
    audit_repo: Audit,
) -> Response:
    try:
        goal = ReserveGoal(Money(body.monthly_cost, Currency(currency)), body.months)
        cases.set_goal(repo, reserve_repo, audit_repo, user_id, goal)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/goal/{currency}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_goal(
    currency: CurrencyCode,
    user_id: CurrentUserId,
    repo: Ledger,
    reserve_repo: Reserve,
    audit_repo: Audit,
) -> Response:
    try:
        cases.delete_goal(repo, reserve_repo, audit_repo, user_id, Currency(currency))
    except cases.ReserveGoalNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
