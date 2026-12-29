"""Rentabilidade da carteira contra CDI, Selic, IPCA, Ibovespa, IFIX, dólar e S&P 500 (ADR 0015):
`GET /portfolio/returns`. Com `combined=true` (em reais), a carteira inteira, com o dólar
pela PTAX de cada dia (ADR 0019)."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    HoldingRepository,
    IncomeRepository,
    IndexRateRepository,
    LedgerRepository,
    PriceHistoryRepository,
)
from carteira.api.class_filter import chosen_class
from carteira.api.deps import (
    CurrentUserId,
    Today,
    assets,
    get_inflation_provider,
    get_ptax_provider,
    get_rate_provider,
    get_selic_provider,
    holdings,
    index_rates,
    ledger,
    price_history,
    require_web_client,
)
from carteira.api.deps import income as income_repository
from carteira.api.formatting import cents, index, index_out, pct_out
from carteira.api.report_gate import ReportBusyError, ReportGate, get_returns_gate
from carteira.api.routes.holdings import ClassName
from carteira.api.routes.market import get_public_history_provider
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.application import holdings as holdings_cases
from carteira.application import returns as returns_cases
from carteira.application import value_history as value_history_cases
from carteira.application.compared_assets import compared_codes
from carteira.application.public_history import PublicHistoryProvider
from carteira.domain.benchmark import RateProvider, SelicProvider
from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingMark, value_marks
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import PriceHistoryProvider, QuoteProvider, UsdRateProvider
from carteira.domain.money import Currency

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])


class ReturnsPointOut(BaseModel):
    date: date
    # Índices em base 100 no primeiro ponto (nulos quando o índice não tem dado).
    portfolio: str
    drawdown: str
    cdi: str | None
    ipca: str | None
    ibovespa: str | None
    dollar: str | None
    sp500: str | None
    selic: str | None
    ifix: str | None


class ReturnsMonthOut(BaseModel):
    month: str
    portfolio: str
    cdi: str | None
    # Ganho em dinheiro no mês (valorização, vendas e proventos) e a parte dos proventos.
    gain: str
    income: str


class ReturnsYearOut(BaseModel):
    year: int
    portfolio: str
    cdi: str | None
    ipca: str | None
    ibovespa: str | None
    dollar: str | None
    sp500: str | None
    selic: str | None
    ifix: str | None
    gain: str
    income: str


class GainOut(BaseModel):
    gain: str
    income: str


class ComparedYearOut(BaseModel):
    year: int
    pct: str


class ComparedAssetOut(BaseModel):
    code: str
    # Base 100, um por ponto de `points`; nulos quando não há preço.
    values: list[str | None]
    # % no período (nulo quando não dá para comparar o período inteiro).
    total: str | None
    years: list[ComparedYearOut]


class ReturnsOut(BaseModel):
    currency: str
    quotes_requested: bool
    # A soma em reais ocorreu (pedida e com dólar; PTAX de cada dia) e, nela, falta de PTAX.
    combined: bool
    # A série soma a renda fixa e os outros investimentos (fora da reserva).
    with_holdings: bool
    fx_missing: bool
    points: list[ReturnsPointOut]
    months: list[ReturnsMonthOut]
    years: list[ReturnsYearOut]
    max_drawdown: str
    # Rentabilidade no período inteiro, em % (nulo sem dado).
    totals: dict[str, str | None]
    # Ganho em dinheiro no período pedido (nulo sem série).
    period_gain: GainOut | None
    # Os ativos pedidos em `compare`, na mesma ordem.
    assets: list[ComparedAssetOut]


def _holding_marks(
    repo: HoldingRepository, user_id: uuid.UUID, currency: Currency
) -> list[list[HoldingMark]]:
    """Os investimentos da moeda, fora a reserva de emergência (também os encerrados, que
    fizeram parte da carteira enquanto existiram)."""
    return [
        value_marks([e.entry for e in view.entries], currency)
        for view in holdings_cases.list_holdings(repo, user_id)
        if view.currency is currency and not view.is_emergency_reserve
    ]


def _one_asset(ticker: str | None, *, only_exchange: bool) -> str | None:
    """O código de `ticker` normalizado; junto com outro recorte = 422."""
    if ticker is None:
        return None
    if not only_exchange:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Um ativo só sai na moeda dele, sem a carteira inteira, a renda fixa nem uma classe.",
        )
    try:
        return normalize_ticker(ticker)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


def _codes(compare: list[str]) -> list[str]:
    try:
        return compared_codes(compare)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/portfolio/returns")
def portfolio_returns(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_returns_gate)],
    repo: Annotated[LedgerRepository, Depends(ledger)],
    asset_repo: Annotated[AssetRepository, Depends(assets)],
    income: Annotated[IncomeRepository, Depends(income_repository)],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    rates: Annotated[IndexRateRepository, Depends(index_rates)],
    holding_repo: Annotated[HoldingRepository, Depends(holdings)],
    cdi: Annotated[RateProvider | None, Depends(get_rate_provider)],
    ipca: Annotated[returns_cases.InflationProvider | None, Depends(get_inflation_provider)],
    ptax: Annotated[UsdRateProvider | None, Depends(get_ptax_provider)],
    selic: Annotated[SelicProvider | None, Depends(get_selic_provider)],
    today: Today,
    quote_provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    public: Annotated[PublicHistoryProvider, Depends(get_public_history_provider)],
    currency: Literal["BRL", "USD"] = "BRL",
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
    since: Annotated[date | None, Query(description="Recomeça em 100 nessa data")] = None,
    combined: Annotated[
        bool, Query(description="Em reais: soma o dólar pela PTAX de cada dia")
    ] = False,
    fixed_income: Annotated[
        bool, Query(description="Soma a renda fixa e os outros investimentos, fora a reserva")
    ] = False,
    ticker: Annotated[
        str | None, Query(min_length=1, max_length=12, description="Só um ativo")
    ] = None,
    asset_class: Annotated[ClassName | None, Query(description="Só uma classe")] = None,
    custom_class: Annotated[
        uuid.UUID | None, Query(description="Classe criada pela pessoa, com a base")
    ] = None,
    compare: Annotated[
        list[str] | None, Query(description="Até 3 ativos para pôr ao lado (só com cotações)")
    ] = None,
) -> ReturnsOut:
    """Rentabilidade ponderada no tempo da carteira em uso, com CDI, IPCA e Ibovespa nos
    mesmos dias (real), meses e maior queda. Uma série por pessoa de cada vez. Sem
    `quotes=true`, o valor de cada dia é o custo (a tela pede para ligar as cotações)."""
    money = Currency(currency)
    if combined and money is not Currency.BRL:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "A carteira inteira só sai em reais."
        )
    if fixed_income and asset_class is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Uma classe da bolsa não soma a renda fixa."
        )
    code = _one_asset(
        ticker, only_exchange=not (combined or fixed_income or asset_class is not None)
    )
    codes = _codes(compare or [])
    chosen = chosen_class(
        asset_repo,
        user_id,
        asset_class,
        custom_class,
        [Currency.BRL, Currency.USD] if combined else [money],
    )
    sources = value_history_cases.Sources(
        ledger=repo,
        assets=asset_repo,
        income=income,
        prices=prices,
        history=history_provider if quotes else None,
        quotes=quote_provider if quotes else None,
    )
    try:
        with gate.slot(user_id):
            result = returns_cases.load_returns(
                sources,
                returns_cases.Benchmarks(rates=rates, cdi=cdi, ipca=ipca, ptax=ptax, selic=selic),
                user_id,
                currency=money,
                today=today,
                since=since,
                combined=combined,
                holdings=_holding_marks(holding_repo, user_id, money) if fixed_income else None,
                ticker=code,
                asset_class=chosen,
                compared=(public, codes) if codes else None,
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A rentabilidade já está sendo montada."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except value_history_cases.TooManyAssetsError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar a rentabilidade com os dados salvos.",
        ) from None
    return ReturnsOut(
        currency=money,
        quotes_requested=quotes,
        combined=result.combined,
        with_holdings=result.with_holdings,
        fx_missing=result.fx_missing,
        points=[
            ReturnsPointOut(
                date=p.day,
                portfolio=index(p.portfolio),
                drawdown=cents(p.drawdown),
                cdi=index_out(p.cdi),
                ipca=index_out(p.ipca),
                ibovespa=index_out(p.ibovespa),
                dollar=index_out(p.dollar),
                sp500=index_out(p.sp500),
                selic=index_out(p.selic),
                ifix=index_out(p.ifix),
            )
            for p in result.points
        ],
        months=[
            ReturnsMonthOut(
                month=str(m.month),
                portfolio=cents(m.portfolio),
                cdi=pct_out(m.cdi),
                gain=cents(m.gain.gain),
                income=cents(m.gain.income),
            )
            for m in result.months
        ],
        years=[
            ReturnsYearOut(
                year=y.year,
                portfolio=cents(y.portfolio),
                cdi=pct_out(y.cdi),
                ipca=pct_out(y.ipca),
                ibovespa=pct_out(y.ibovespa),
                dollar=pct_out(y.dollar),
                sp500=pct_out(y.sp500),
                selic=pct_out(y.selic),
                ifix=pct_out(y.ifix),
                gain=cents(y.gain.gain),
                income=cents(y.gain.income),
            )
            for y in result.years
        ],
        max_drawdown=cents(result.max_drawdown),
        totals={key: pct_out(value) for key, value in result.totals.items()},
        period_gain=(
            None
            if result.period_gain is None
            else GainOut(
                gain=cents(result.period_gain.gain),
                income=cents(result.period_gain.income),
            )
        ),
        assets=[
            ComparedAssetOut(
                code=asset.code,
                values=[index_out(value) for value in asset.values],
                total=pct_out(asset.total),
                years=[
                    ComparedYearOut(year=year, pct=cents(pct))
                    for year, pct in sorted(asset.years.items())
                ],
            )
            for asset in result.assets
        ],
    )
