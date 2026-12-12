"""Número mágico e metas por ativo da carteira ativa.

- `GET /portfolio/magic-number`: por ativo, quantas unidades são precisas para o
  rendimento comprar mais uma (média do ano, 12 meses e último pagamento), o mês a mês
  desde janeiro e o progresso da meta. Com `quotes=true`, busca cotações (só os códigos
  saem do computador). Sempre com o header
  anti-CSRF; um relatório por pessoa de cada vez e até 300 ativos.
- `PUT /portfolio/asset-goals`: troca as metas (quantidade ou valor, em etapas) de um ou
  vários ativos de uma vez; etapas vazias apagam. 404 se algum nunca foi negociado pela
  pessoa nesta carteira.
"""

from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AssetGoalRepository,
    AssetRepository,
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    asset_goals,
    assets,
    audit,
    income,
    ledger,
    require_web_client,
)
from carteira.api.formatting import cents, money_out, pct_out, plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_magic_gate
from carteira.api.routes.portfolio import get_quote_provider
from carteira.application import magic_number as cases
from carteira.application.allocation import AssetNotFoundError
from carteira.domain.errors import DomainError
from carteira.domain.market import QuoteProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.asset_goals import MAX_STEPS, GoalKind, GoalProgress

router = APIRouter(
    prefix="/portfolio", tags=["número mágico"], dependencies=[Depends(require_web_client)]
)
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Income = Annotated[IncomeRepository, Depends(income)]
Goals = Annotated[AssetGoalRepository, Depends(asset_goals)]
Audit = Annotated[AuditRepository, Depends(audit)]
_UNIT_STEP = Decimal("0.00000001")  # preço e rendimento por unidade, como no banco
type KindName = Literal["quantity", "value"]


class LevelOut(BaseModel):
    level: int
    quantity: str
    missing_quantity: str
    missing_cost: str
    progress_pct: str


class BasisOut(BaseModel):
    income_per_unit: str
    magic_number: int | None
    missing_quantity: str | None
    missing_cost: str | None
    income: str
    progress_pct: str | None
    level: int | None
    next_level: LevelOut | None
    round_level: LevelOut | None


class BasesOut(BaseModel):
    year_average: BasisOut | None
    twelve_months: BasisOut | None
    last_payment: BasisOut | None


class MonthOut(BaseModel):
    month: str
    income_per_unit: str
    average_per_unit: str | None
    magic_number: int | None
    quantity: str


class GoalStepOut(BaseModel):
    target: str
    reached: bool


class GoalOut(BaseModel):
    kind: KindName
    steps: list[GoalStepOut]
    current: str | None
    active: str | None
    progress_pct: str | None
    missing: str | None
    missing_quantity: str | None
    missing_cost: str | None
    done: bool


class AssetOut(BaseModel):
    ticker: str
    currency: str
    asset_class: str
    quantity: str
    price: str | None
    price_source: Literal["quote", "average_cost"] | None
    months_paid: int
    last_paid_on: date | None
    bases: BasesOut
    months: list[MonthOut]
    goal: GoalOut | None


class ReportOut(BaseModel):
    quotes_requested: bool
    month: str
    assets: list[AssetOut]


class GoalsIn(BaseModel):
    tickers: list[Annotated[str, Field(min_length=1, max_length=16)]] = Field(
        min_length=1, max_length=cases.MAX_TICKERS
    )
    kind: KindName
    # NUMERIC(28, 10): até 15 dígitos inteiros e 10 casas.
    steps: list[
        Annotated[Decimal, Field(gt=0, lt=Decimal(10) ** 15, max_digits=25, decimal_places=10)]
    ] = Field(max_length=MAX_STEPS)


@router.get("/magic-number")
def magic_number_report(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_magic_gate)],
    repo: Ledger,
    asset_repo: Assets,
    income_repo: Income,
    goal_repo: Goals,
    today: Today,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query(description="Busca cotações (envia só os tickers)")] = False,
) -> ReportOut:
    repos = cases.Repositories(repo, asset_repo, income_repo, goal_repo)
    try:
        with gate.slot(user_id):
            items = cases.load_report(
                repos, user_id, today=today, provider=provider if quotes else None
            )
            return ReportOut(
                quotes_requested=quotes,
                month=today.strftime("%Y-%m"),
                assets=[_asset_out(item) for item in items],
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "As metas já estão sendo montadas. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except cases.TooManyAssetsError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível calcular com os dados salvos.",
        ) from None


@router.put("/asset-goals", status_code=status.HTTP_204_NO_CONTENT)
def set_asset_goals(
    body: GoalsIn,
    user_id: CurrentUserId,
    repo: Ledger,
    goal_repo: Goals,
    audit_repo: Audit,
) -> Response:
    change = cases.GoalChange(body.tickers, GoalKind(body.kind), body.steps)
    try:
        cases.set_goals(repo, goal_repo, audit_repo, user_id, change)
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _unit(value: Decimal) -> str:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return plain(value.quantize(_UNIT_STEP, rounding=ROUND_HALF_EVEN))


def _optional_quantity(value: Decimal | None) -> str | None:
    return None if value is None else plain(value)


def _asset_out(item: cases.AssetMagic) -> AssetOut:
    return AssetOut(
        ticker=item.ticker,
        currency=item.currency.value,
        asset_class=item.asset_class.value,
        quantity=plain(item.quantity),
        price=None if item.price is None else _unit(item.price.amount),
        price_source=None if item.price_source is None else item.price_source.value,
        months_paid=item.months_paid,
        last_paid_on=item.last_paid_on,
        bases=BasesOut(
            year_average=_basis_out(item.year_average),
            twelve_months=_basis_out(item.twelve_months),
            last_payment=_basis_out(item.last_payment),
        ),
        months=[
            MonthOut(
                month=month.month.strftime("%Y-%m"),
                income_per_unit=_unit(month.income_per_unit),
                average_per_unit=None
                if month.average_per_unit is None
                else _unit(month.average_per_unit),
                magic_number=month.magic_number,
                quantity=plain(month.quantity),
            )
            for month in item.months
        ],
        goal=None if item.goal is None else _goal_out(item.goal),
    )


def _basis_out(view: cases.BasisView | None) -> BasisOut | None:
    if view is None:
        return None
    return BasisOut(
        income_per_unit=_unit(view.income_per_unit),
        magic_number=view.magic_number,
        missing_quantity=_optional_quantity(view.missing_quantity),
        missing_cost=None if view.missing_cost is None else money_out(view.missing_cost),
        income=money_out(view.income),
        progress_pct=pct_out(view.progress_pct),
        level=view.level,
        next_level=_level_out(view.next_level),
        round_level=_level_out(view.round_level),
    )


def _level_out(step: cases.LevelStep | None) -> LevelOut | None:
    if step is None:
        return None
    return LevelOut(
        level=step.level,
        quantity=plain(step.quantity),
        missing_quantity=plain(step.missing_quantity),
        missing_cost=money_out(step.missing_cost),
        progress_pct=pct_out(step.progress_pct) or "0",
    )


def _goal_out(goal: GoalProgress) -> GoalOut:
    # Meta por valor em centavos; por quantidade, como veio.
    amount = cents if goal.kind is GoalKind.VALUE else plain

    def optional(value: Decimal | None) -> str | None:
        return None if value is None else amount(value)

    return GoalOut(
        kind=goal.kind.value,
        steps=[GoalStepOut(target=plain(s.target), reached=s.reached) for s in goal.steps],
        current=optional(goal.current),
        active=None if goal.active is None else plain(goal.active),
        progress_pct=pct_out(goal.progress_pct),
        missing=optional(goal.missing),
        missing_quantity=_optional_quantity(goal.missing_quantity),
        missing_cost=None if goal.missing_cost is None else money_out(goal.missing_cost),
        done=goal.done,
    )
