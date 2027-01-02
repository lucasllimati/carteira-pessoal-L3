"""Classes de ativo, metas por classe e plano de aporte.

- `PUT /assets/{ticker}`: escolhe a classe do ativo (404 se nunca foi negociado pela
  pessoa; 422 se a classe não combina com a moeda). `DELETE` volta para a sugestão.
- `PUT /assets/{ticker}/ceiling`: grava o preço teto do ativo, na moeda dele (404 se
  nunca foi negociado pela pessoa). `DELETE` tira o teto.
- `PUT /allocation/targets`: troca as metas de uma moeda (somam 100%; vazio apaga).
- `PUT /allocation/tickers`: troca as metas por ativo de uma classe (somam 100%;
  vazio apaga). Cada ativo precisa estar naquela classe e moeda (422 se não).
- `GET`/`PUT /allocation/region`: meta (%) da carteira em uso no exterior (a região do
  cadastro de cada ativo); o resto é Brasil. Vazio tira a meta.
- `GET`/`PUT /allocation/rebalance`: lembrete de rebalancear da pessoa (distância da meta da
  classe em pontos e de quantos em quantos meses); `POST /allocation/rebalance/reviewed`
  marca hoje como a última revisão. Nenhuma ordem é sugerida.
- `POST /allocation/plan`: quanto do aporte vai para cada classe e, com metas por
  ativo, para cada ativo (sem os acima do preço teto). O valor vai no corpo, nunca na
  URL (URLs aparecem em logs de acesso). Com `quotes`, busca cotações (só os tickers
  saem do computador, como em `GET /portfolio?quotes=true`).
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    ConcentrationRepository,
    HoldingRepository,
    LedgerRepository,
    RebalanceReminder,
    RebalanceRepository,
    WatchlistRepository,
)
from carteira.api.custom_class_out import CustomClassRef, custom_ref
from carteira.api.deps import (
    CurrentPortfolio,
    CurrentUserId,
    PortfolioNotFoundError,
    Today,
    allocation,
    asset_settings,
    assets,
    audit,
    concentration,
    holdings,
    ledger,
    portfolios,
    rebalance,
    require_web_client,
    watchlist,
)
from carteira.api.formatting import money_out, pct_out, plain
from carteira.api.routes.holdings import ClassName
from carteira.api.routes.portfolio import get_quote_provider, holding_values
from carteira.application import allocation as cases
from carteira.application import asset_settings as settings_cases
from carteira.application.custom_classes import MAX_CLASSES
from carteira.application.holdings import list_holdings
from carteira.application.imports import load_portfolio
from carteira.domain.errors import DomainError
from carteira.domain.finance.cards import add_months
from carteira.domain.market import QuoteProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.custom_classes import ClassNotFoundError
from carteira.domain.portfolio.valuation import value_positions

router = APIRouter(tags=["alocação"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Allocation = Annotated[AllocationRepository, Depends(allocation)]
Concentration = Annotated[ConcentrationRepository, Depends(concentration)]
Rebalance = Annotated[RebalanceRepository, Depends(rebalance)]
Portfolios = Annotated[PortfolioRepository, Depends(portfolios)]
Audit = Annotated[AuditRepository, Depends(audit)]
Holdings = Annotated[HoldingRepository, Depends(holdings)]
Settings = Annotated[AssetSettingsRepository, Depends(asset_settings)]
Watchlist = Annotated[WatchlistRepository, Depends(watchlist)]
MAX_TICKER_TARGETS = 60
_CLASS_NOT_FOUND = "Classe não encontrada."


class AssetClassIn(BaseModel):
    asset_class: ClassName
    # Classe criada pela pessoa (ADR 0035); `asset_class` é a base dela. Sem ela, vale a fixa.
    custom_class_id: uuid.UUID | None = None


class AssetClassOut(BaseModel):
    ticker: str
    asset_class: str


class CeilingIn(BaseModel):
    # NUMERIC(20, 8): até 12 dígitos inteiros.
    price: Decimal = Field(gt=0, lt=Decimal(10) ** 12, max_digits=20, decimal_places=8)


class CeilingOut(BaseModel):
    ticker: str
    ceiling_price: str
    currency: str


class TargetsIn(BaseModel):
    currency: Literal["BRL", "USD"]
    # Todas as classes de uma moeda de uma vez (a lista completa tem len(AssetClass)).
    targets: dict[ClassName, Decimal] = Field(max_length=len(AssetClass))
    # As das classes criadas pela pessoa; somam 100% junto com as fixas.
    custom_targets: dict[uuid.UUID, Decimal] = Field(default={}, max_length=MAX_CLASSES)


class TickerTargetsIn(BaseModel):
    currency: Literal["BRL", "USD"]
    asset_class: ClassName
    custom_class_id: uuid.UUID | None = None
    targets: dict[Annotated[str, Field(max_length=16)], Decimal] = Field(
        max_length=MAX_TICKER_TARGETS
    )


class PlanIn(BaseModel):
    currency: Literal["BRL", "USD"]
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    quotes: bool = False


class PlanTickerOut(BaseModel):
    ticker: str
    amount: str
    current_value: str
    target_pct: str
    price: str | None = None
    # Cotas inteiras que cabem no valor (só em reais e com cotação).
    quantity: str | None = None
    # A nota de 1 a 5 que a pessoa deu na lista de acompanhamento (`None` = sem nota).
    priority: int | None = None


class PlanItemOut(BaseModel):
    asset_class: str
    custom_class: CustomClassRef | None = None
    amount: str
    current_value: str
    target_pct: str
    after_pct: str
    has_ticker_targets: bool = False
    tickers: list[PlanTickerOut] = []
    above_ceiling: list[str] = []
    # Com preço teto e sem cotação agora: ficam de fora (só com `quotes`).
    unpriced: list[str] = []
    # Já passaram do limite por ativo da pessoa: ficam de fora da divisão da classe.
    over_asset_limit: list[str] = []
    # Depois do aporte a classe passa do limite de concentração da pessoa (se houver).
    over_class_limit: bool = False


class PlanOut(BaseModel):
    currency: str
    amount: str
    quotes_requested: bool
    class_limit_pct: str | None = None
    asset_limit_pct: str | None = None
    items: list[PlanItemOut]


class LimitsIn(BaseModel):
    """Limite de concentração (% da carteira); vazio = sem limite."""

    asset_pct: Decimal | None = Field(default=None, ge=1, le=100, decimal_places=2)
    class_pct: Decimal | None = Field(default=None, ge=1, le=100, decimal_places=2)


class LimitsOut(BaseModel):
    asset_pct: str | None
    class_pct: str | None


def _limits_out(limits: tuple[Decimal | None, Decimal | None]) -> LimitsOut:
    return LimitsOut(
        asset_pct=plain(limits[0]) if limits[0] is not None else None,
        class_pct=plain(limits[1]) if limits[1] is not None else None,
    )


@router.get("/allocation/limits")
def get_limits(user_id: CurrentUserId, limits_repo: Concentration) -> LimitsOut:
    return _limits_out(limits_repo.get(user_id))


@router.put("/allocation/limits")
def set_limits(
    body: LimitsIn, user_id: CurrentUserId, limits_repo: Concentration, audit_repo: Audit
) -> LimitsOut:
    limits_repo.set(user_id, body.asset_pct, body.class_pct)
    audit_repo.record(user_id, "allocation.limits_set", "Limites de concentração")
    return _limits_out(limits_repo.get(user_id))


class RebalanceIn(BaseModel):
    """Quando avisar; vazio = sem aviso."""

    distance_points: Decimal | None = Field(
        default=None, ge=1, le=50, max_digits=4, decimal_places=2
    )
    every_months: int | None = Field(default=None, ge=1, le=24)


class RebalanceOut(BaseModel):
    distance_points: str | None
    every_months: int | None
    reviewed_on: date | None
    next_on: date | None  # a próxima revisão; nula sem intervalo


def _rebalance_out(found: RebalanceReminder) -> RebalanceOut:
    due = (
        add_months(found.reviewed_on, found.every_months)
        if found.reviewed_on is not None and found.every_months is not None
        else None
    )
    return RebalanceOut(
        distance_points=plain(found.distance_points) if found.distance_points is not None else None,
        every_months=found.every_months,
        reviewed_on=found.reviewed_on,
        next_on=due,
    )


@router.get("/allocation/rebalance")
def get_rebalance(user_id: CurrentUserId, repo: Rebalance) -> RebalanceOut:
    return _rebalance_out(repo.get(user_id))


@router.put("/allocation/rebalance")
def set_rebalance(
    body: RebalanceIn, user_id: CurrentUserId, repo: Rebalance, audit_repo: Audit, today: Today
) -> RebalanceOut:
    repo.set(user_id, body.distance_points, body.every_months, today)
    audit_repo.record(user_id, "allocation.rebalance_set", "Lembrete de rebalancear")
    return _rebalance_out(repo.get(user_id))


@router.post("/allocation/rebalance/reviewed")
def mark_rebalance_reviewed(
    user_id: CurrentUserId, repo: Rebalance, audit_repo: Audit, today: Today
) -> RebalanceOut:
    repo.mark_reviewed(user_id, today)
    audit_repo.record(user_id, "allocation.rebalance_reviewed", "Carteira revisada")
    return _rebalance_out(repo.get(user_id))


class RegionIn(BaseModel):
    """Meta (%) da carteira no exterior; vazio = sem meta."""

    exterior_pct: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)


class RegionOut(BaseModel):
    exterior_pct: str | None


def _region_out(target: Decimal | None) -> RegionOut:
    return RegionOut(exterior_pct=plain(target) if target is not None else None)


@router.get("/allocation/region")
def get_region_target(
    user_id: CurrentUserId, portfolio_id: CurrentPortfolio, repo: Portfolios
) -> RegionOut:
    return _region_out(repo.exterior_target(user_id, portfolio_id))


@router.put("/allocation/region")
def set_region_target(
    body: RegionIn,
    user_id: CurrentUserId,
    portfolio_id: CurrentPortfolio,
    repo: Portfolios,
    audit_repo: Audit,
) -> RegionOut:
    if not repo.set_exterior_target(user_id, portfolio_id, body.exterior_pct):
        # Outra aba apagou a carteira entre a conferência do header e a gravação.
        raise PortfolioNotFoundError
    audit_repo.record(user_id, "allocation.region_set", "Meta Brasil e exterior")
    return _region_out(body.exterior_pct)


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
            custom_class_id=body.custom_class_id,
        )
    except (cases.AssetNotFoundError, ClassNotFoundError) as exc:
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


@router.put("/assets/{ticker}/ceiling")
def set_ceiling(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: str,
    body: CeilingIn,
    user_id: CurrentUserId,
    repo: Ledger,
    settings_repo: Settings,
    audit_repo: Audit,
) -> CeilingOut:
    try:
        ceiling = settings_cases.set_ceiling(
            repo, settings_repo, audit_repo, user_id, ticker, body.price
        )
    except cases.AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return CeilingOut(
        ticker=ticker.strip().upper(),
        ceiling_price=plain(ceiling.amount),
        currency=ceiling.currency,
    )


@router.delete("/assets/{ticker}/ceiling", status_code=status.HTTP_204_NO_CONTENT)
def clear_ceiling(
    ticker: str, user_id: CurrentUserId, repo: Ledger, settings_repo: Settings, audit_repo: Audit
) -> Response:
    try:
        settings_cases.clear_ceiling(repo, settings_repo, audit_repo, user_id, ticker)
    except cases.AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/allocation/tickers", status_code=status.HTTP_204_NO_CONTENT)
def set_ticker_targets(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: TickerTargetsIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    settings_repo: Settings,
    audit_repo: Audit,
) -> Response:
    try:
        settings_cases.set_ticker_targets(
            repo,
            asset_repo,
            settings_repo,
            audit_repo,
            user_id,
            settings_cases.TickerTargetsChange(
                currency=Currency(body.currency),
                asset_class=AssetClass(body.asset_class),
                targets=body.targets,
                custom_class_id=body.custom_class_id,
            ),
        )
    except ClassNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _CLASS_NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/allocation/targets", status_code=status.HTTP_204_NO_CONTENT)
def set_targets(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: TargetsIn,
    user_id: CurrentUserId,
    repo: Ledger,
    allocation_repo: Allocation,
    asset_repo: Assets,
    audit_repo: Audit,
) -> Response:
    try:
        cases.set_targets(
            repo,
            allocation_repo,
            asset_repo,
            audit_repo,
            user_id,
            Currency(body.currency),
            {AssetClass(name): value for name, value in body.targets.items()},
            body.custom_targets,
        )
    except ClassNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _CLASS_NOT_FOUND) from None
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
    settings_repo: Settings,
    limits_repo: Concentration,
    watch_repo: Watchlist,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
) -> PlanOut:
    currency = Currency(body.currency)
    asset_limit, class_limit = limits_repo.get(user_id)
    try:
        state = load_portfolio(repo, user_id).state
        positions = sorted(state.positions.values(), key=lambda p: p.ticker)
        person = cases.load_classes(asset_repo, user_id)
        settings = settings_cases.load_settings(settings_repo, user_id, person)
        known = set(repo.currencies_of(user_id, (s.ticker for s in settings)))
        by_class = {
            asset_class: values
            for (target_currency, asset_class), values in settings_cases.ticker_targets(
                settings, person, known
            ).items()
            if target_currency == currency
        }
        # Só os tickers da moeda do aporte saem do computador (posições e metas).
        wanted = {p.ticker: currency for p in positions if p.total_cost.currency == currency} | {
            ticker: currency for values in by_class.values() for ticker in values
        }
        quotes = provider.get_quotes(wanted) if body.quotes and wanted else {}
        valued = value_positions(positions, quotes)
        classes = cases.resolve_keys(((p.ticker, p.total_cost.currency) for p in positions), person)
        targets = cases.load_targets(allocation_repo, user_id, person).get(currency, {})
        extra = holding_values(list_holdings(holding_repo, user_id, person))
        items = cases.contribution_plan(
            valued,
            classes,
            targets,
            Money(body.amount, currency),
            extra,
            cases.TickerSplit(
                targets=by_class,
                ceilings=settings_cases.ceilings(settings),
                quotes=quotes,
                quotes_requested=body.quotes,
                asset_limit=asset_limit,
                priorities=watch_repo.priorities(user_id),
            ),
        )
    except (DomainError, ArithmeticError) as exc:
        message = str(exc) if isinstance(exc, DomainError) else "Valores fora do intervalo."
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message) from None
    return PlanOut(
        class_limit_pct=plain(class_limit) if class_limit is not None else None,
        asset_limit_pct=plain(asset_limit) if asset_limit is not None else None,
        currency=currency,
        amount=money_out(Money(body.amount, currency)),
        quotes_requested=body.quotes,
        items=[
            PlanItemOut(
                asset_class=item.asset_class.value,
                custom_class=custom_ref(item.asset_class),
                amount=money_out(item.amount),
                current_value=money_out(item.current_value),
                target_pct=pct_out(item.target_pct) or "0.00",
                after_pct=pct_out(item.after_pct) or "0.00",
                has_ticker_targets=item.has_ticker_targets,
                tickers=[_plan_ticker_out(ticker) for ticker in item.tickers],
                above_ceiling=list(item.above_ceiling),
                unpriced=list(item.unpriced),
                over_asset_limit=list(item.over_asset_limit),
                over_class_limit=class_limit is not None and item.after_pct > class_limit,
            )
            for item in items
        ],
    )


def _plan_ticker_out(item: cases.TickerPlanItem) -> PlanTickerOut:
    return PlanTickerOut(
        ticker=item.ticker,
        amount=money_out(item.amount),
        current_value=money_out(item.current_value),
        target_pct=pct_out(item.target_pct) or "0.00",
        price=None if item.price is None else money_out(item.price),
        quantity=None if item.quantity is None else plain(item.quantity),
        priority=item.priority,
    )
