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
    IndexRateRepository,
    LedgerRepository,
    ReserveRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    audit,
    get_rate_provider,
    index_rates,
    main_holdings,
    main_ledger,
    require_web_client,
    reserve,
)
from carteira.api.formatting import money_out, pct_out
from carteira.api.routes.holdings import (
    HoldingVsCdiOut,
    MonthYieldOut,
    month_yield_out,
    rates_for,
    vs_cdi_out,
)
from carteira.application import benchmark
from carteira.application import reserve as cases
from carteira.application.holdings import list_holdings
from carteira.domain.benchmark import RateProvider
from carteira.domain.errors import DomainError
from carteira.domain.holdings import MAX_RESERVE_MONTHS, ReserveGoal
from carteira.domain.money import Currency, Money

router = APIRouter(prefix="/reserve", tags=["reserva de emergência"])
Holdings = Annotated[HoldingRepository, Depends(main_holdings)]
Reserve = Annotated[ReserveRepository, Depends(reserve)]
Ledger = Annotated[LedgerRepository, Depends(main_ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
IndexRates = Annotated[IndexRateRepository, Depends(index_rates)]
Rates = Annotated[RateProvider | None, Depends(get_rate_provider)]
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
    locked_value: str
    cdi: "ReserveCdiOut | None" = None


class HoldingCdiOut(BaseModel):
    holding_id: str
    vs_cdi: HoldingVsCdiOut


class ReserveCdiOut(BaseModel):
    """12 meses contra o CDI: média dos investimentos ponderada pelo valor atual."""

    pct_of_cdi: str | None
    holdings: list[HoldingCdiOut]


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
        locked_value=money_out(view.locked_value),
    )


@router.get("")
def overview(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    user_id: CurrentUserId,
    holding_repo: Holdings,
    reserve_repo: Reserve,
    today: Today,
    rate_repo: IndexRates,
    provider: Rates,
) -> list[ReserveOut]:
    views = cases.reserve_overview(holding_repo, reserve_repo, user_id, today)
    if not any(view.currency is Currency.BRL and view.holdings for view in views):
        return [reserve_out(view) for view in views]
    reserve_holdings = [
        h
        for h in list_holdings(holding_repo, user_id)
        if h.is_emergency_reserve and h.currency is Currency.BRL and not h.summary.closed
    ]
    cdi = benchmark.reserve_vs_cdi(reserve_holdings, rates_for(rate_repo, provider, today), today)
    out = []
    for view in views:
        item = reserve_out(view)
        if view.currency is Currency.BRL and cdi is not None:
            item.cdi = ReserveCdiOut(
                pct_of_cdi=pct_out(cdi.pct_of_cdi),
                holdings=[
                    HoldingCdiOut(holding_id=str(h.holding_id), vs_cdi=detail)
                    for h in cdi.holdings
                    if (detail := vs_cdi_out(h)) is not None
                ],
            )
        out.append(item)
    return out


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
