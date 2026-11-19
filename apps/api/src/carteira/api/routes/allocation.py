"""Classes de ativo, metas por classe e plano de aporte.

- `PUT /assets/{ticker}`: escolhe a classe do ativo (404 se nunca foi negociado pela
  pessoa; 422 se a classe não combina com a moeda). `DELETE` volta para a sugestão.
- `PUT /allocation/targets`: troca as metas de uma moeda (somam 100%; vazio apaga).
- `POST /allocation/plan`: quanto do aporte vai para cada classe. O valor vai no
  corpo, nunca na URL (URLs aparecem em logs de acesso). Com `quotes`, busca cotações
  (só os tickers saem do computador, como em `GET /portfolio?quotes=true`).
"""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetRepository,
    AuditRepository,
    HoldingRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    allocation,
    assets,
    audit,
    holdings,
    ledger,
    require_web_client,
)
from carteira.api.formatting import money_out, pct_out
from carteira.api.routes.holdings import ClassName
from carteira.api.routes.portfolio import get_quote_provider, holding_values
from carteira.application import allocation as cases
from carteira.application.holdings import list_holdings
from carteira.application.imports import load_portfolio
from carteira.domain.errors import DomainError
from carteira.domain.market import QuoteProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.valuation import value_positions

router = APIRouter(tags=["alocação"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Allocation = Annotated[AllocationRepository, Depends(allocation)]
Audit = Annotated[AuditRepository, Depends(audit)]
Holdings = Annotated[HoldingRepository, Depends(holdings)]


class AssetClassIn(BaseModel):
    asset_class: ClassName


class AssetClassOut(BaseModel):
    ticker: str
    asset_class: str


class TargetsIn(BaseModel):
    currency: Literal["BRL", "USD"]
    targets: dict[ClassName, Decimal] = Field(max_length=8)


class PlanIn(BaseModel):
    currency: Literal["BRL", "USD"]
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    quotes: bool = False


class PlanItemOut(BaseModel):
    asset_class: str
    amount: str
    current_value: str
    target_pct: str
    after_pct: str


class PlanOut(BaseModel):
    currency: str
    amount: str
    quotes_requested: bool
    items: list[PlanItemOut]


def _unprocessable(exc: DomainError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.put("/assets/{ticker}")
def set_asset_class(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: str,
    body: AssetClassIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    audit_repo: Audit,
) -> AssetClassOut:
    try:
        cases.set_asset_class(
            repo,
            asset_repo,
            audit_repo,
            user_id,
            ticker=ticker,
            asset_class=AssetClass(body.asset_class),
        )
    except cases.AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return AssetClassOut(ticker=ticker.strip().upper(), asset_class=body.asset_class)


@router.delete("/assets/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
def reset_asset_class(
    ticker: str, user_id: CurrentUserId, repo: Ledger, asset_repo: Assets, audit_repo: Audit
) -> Response:
    try:
        cases.reset_asset_class(repo, asset_repo, audit_repo, user_id, ticker)
    except cases.AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/allocation/targets", status_code=status.HTTP_204_NO_CONTENT)
def set_targets(
    body: TargetsIn,
    user_id: CurrentUserId,
    repo: Ledger,
    allocation_repo: Allocation,
    audit_repo: Audit,
) -> Response:
    try:
        cases.set_targets(
            repo,
            allocation_repo,
            audit_repo,
            user_id,
            Currency(body.currency),
            {AssetClass(name): value for name, value in body.targets.items()},
        )
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/allocation/plan")
def plan(
    *,
    body: PlanIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    allocation_repo: Allocation,
    holding_repo: Holdings,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
) -> PlanOut:
    currency = Currency(body.currency)
    try:
        state = load_portfolio(repo, user_id).state
        positions = sorted(state.positions.values(), key=lambda p: p.ticker)
        quotes = (
            provider.get_quotes({p.ticker: p.total_cost.currency for p in positions})
            if body.quotes and positions
            else {}
        )
        valued = value_positions(positions, quotes)
        classes = cases.resolve_classes(
            ((p.ticker, p.total_cost.currency) for p in positions), asset_repo.classes(user_id)
        )
        targets = cases.parse_targets(allocation_repo.targets(user_id)).get(currency, {})
        extra = holding_values(list_holdings(holding_repo, user_id))
        items = cases.contribution_plan(
            valued, classes, targets, Money(body.amount, currency), extra
        )
    except (DomainError, ArithmeticError) as exc:
        message = str(exc) if isinstance(exc, DomainError) else "Valores fora do intervalo."
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message) from None
    return PlanOut(
        currency=currency,
        amount=money_out(Money(body.amount, currency)),
        quotes_requested=body.quotes,
        items=[
            PlanItemOut(
                asset_class=item.asset_class.value,
                amount=money_out(item.amount),
                current_value=money_out(item.current_value),
                target_pct=pct_out(item.target_pct) or "0.00",
                after_pct=pct_out(item.after_pct) or "0.00",
            )
            for item in items
        ],
    )
