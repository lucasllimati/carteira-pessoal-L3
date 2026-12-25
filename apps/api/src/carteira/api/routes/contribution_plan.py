"""Aporte mensal planejado e feito da carteira em uso.

- `GET /contribution-plan?until=AAAA-MM`: 12 meses por moeda até `until` (sem ele, o mês
  atual), com o combinado e o feito (bolsa e renda fixa, entradas menos saídas, reserva
  fora). É o "aporte do mês" de todas as telas: plano, fechamento e simulador.
- `PUT /contribution-plan`: combina o valor por mês numa moeda, a partir do mês atual;
  vazio tira o plano. Os meses passados não mudam.
"""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    ContributionPlanRepository,
    HoldingRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    audit,
    contribution_plans,
    holdings,
    ledger,
    require_web_client,
)
from carteira.api.formatting import cents
from carteira.api.report_gate import ReportBusyError, ReportGate, get_contribution_plan_gate
from carteira.api.routes.finance import calendar_month
from carteira.application import contribution_plan as cases
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency

router = APIRouter(
    prefix="/contribution-plan",
    tags=["aporte planejado"],
    dependencies=[Depends(require_web_client)],
)
Plans = Annotated[ContributionPlanRepository, Depends(contribution_plans)]


class MonthOut(BaseModel):
    month: str
    planned: str | None
    done: str
    stocks: str
    holdings: str


class CurrencyOut(BaseModel):
    currency: str
    months: list[MonthOut]


class PlanIn(BaseModel):
    currency: Literal["BRL", "USD"]
    monthly_amount: Decimal | None = Field(
        default=None, gt=0, lt=Decimal(10) ** 12, max_digits=20, decimal_places=2
    )


@router.get("")
def get_contributions(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_contribution_plan_gate)],
    plans: Plans,
    ledger_repo: Annotated[LedgerRepository, Depends(ledger)],
    holding_repo: Annotated[HoldingRepository, Depends(holdings)],
    today: Today,
    until: str | None = None,
) -> list[CurrencyOut]:
    last = calendar_month(until) if until is not None else None
    try:
        with gate.slot(user_id):
            found = cases.load_contributions(
                ledger_repo, holding_repo, plans, user_id, today, until=last
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Os aportes já estão sendo somados. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível somar os aportes com os dados salvos.",
        ) from None
    return [
        CurrencyOut(
            currency=item.currency,
            months=[
                MonthOut(
                    month=str(m.month),
                    planned=cents(m.planned) if m.planned is not None else None,
                    done=cents(m.done),
                    stocks=cents(m.stocks),
                    holdings=cents(m.holdings),
                )
                for m in item.months
            ],
        )
        for item in found
    ]


@router.put("", status_code=status.HTTP_204_NO_CONTENT)
def set_plan(
    body: PlanIn,
    user_id: CurrentUserId,
    plans: Plans,
    audit_repo: Annotated[AuditRepository, Depends(audit)],
    today: Today,
) -> Response:
    cases.set_plan(plans, audit_repo, user_id, Currency(body.currency), body.monthly_amount, today)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
