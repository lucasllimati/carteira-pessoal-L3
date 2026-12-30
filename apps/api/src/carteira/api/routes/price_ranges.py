"""Faixa de preço (Oportunidades) e variação do preço com o gráfico pequeno (Posições).

- `GET /portfolio/price-ranges?currency=BRL|USD&quotes=true`: os ativos abertos na carteira em
  uso e os da lista de acompanhamento, na moeda pedida, com a faixa e a variação de cada
  janela e os pontos do gráfico pequeno de 12 meses. Sempre com o
  header anti-CSRF e uma conta por pessoa de cada vez.
- `GET /portfolio/price-trends?currency=...&days=30|90|365&quotes=true`: para cada ativo aberto,
  quanto o preço variou em 7, 30, 60, 90 dias e 12 meses e os pontos do gráfico pequeno de
  Posições. As mesmas travas.
- Só com `quotes=true` (o opt-in de cotações) o cache de fechamentos é lido e completado, e só
  os códigos vão ao provedor; sem ele a lista vem vazia e nem o cache é tocado (a resposta não
  revela que ativos outra pessoa da instalação já consultou).
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from enum import IntEnum
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import (
    LedgerRepository,
    PriceHistoryRepository,
    WatchlistRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    ledger,
    price_history,
    require_web_client,
    watchlist,
)
from carteira.api.formatting import plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_price_ranges_gate
from carteira.api.routes.portfolio import get_history_provider
from carteira.application import price_ranges as cases
from carteira.application.price_trends import load_price_trends
from carteira.domain.errors import DomainError
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.price_range import WindowRange
from carteira.domain.portfolio.price_trend import PricePath, PriceTrend

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Watchlist = Annotated[WatchlistRepository, Depends(watchlist)]
Prices = Annotated[PriceHistoryRepository, Depends(price_history)]


Gap = Literal["no_data", "short_history", "few_sessions", "possible_split"]


class WindowOut(BaseModel):
    days: int
    # Média, mínima e máxima dos fechamentos da janela; nulos quando a janela é recusada.
    average: str | None
    low: str | None
    low_date: date | None
    high: str | None
    high_date: date | None
    sessions: int
    # Variação do preço em % desde o começo da janela; nula sem o pregão de onde partir.
    change_pct: str | None
    # Por que a janela não tem número: sem pregão na janela, histórico mais curto que ela,
    # menos de 70% dos pregões esperados, ou um salto de 30% ou mais num pregão (possível
    # desdobramento ou grupamento).
    unavailable: Gap | None


class ChartDays(IntEnum):
    """Os períodos do gráfico pequeno (os de `CHART_WINDOWS`)."""

    MONTH = 30
    QUARTER = 90
    YEAR = 365


class ChangeOut(BaseModel):
    days: int
    # Variação do preço em % desde `since`; nula quando a janela é recusada.
    change_pct: str | None
    since: date | None
    unavailable: Gap | None


class PointOut(BaseModel):
    date: date
    close: str


class AssetRangesOut(BaseModel):
    ticker: str
    windows: list[WindowOut]
    # Os fechamentos de 12 meses para o gráfico pequeno: a tela corta no período escolhido.
    points: list[PointOut]


class AssetTrendOut(BaseModel):
    ticker: str
    last_close: str
    last_date: date
    changes: list[ChangeOut]
    # Vazio quando há um salto de 30% ou mais no período (possível desdobramento).
    points: list[PointOut]
    # Oscilação anual do preço, em %; nula com menos de 60 pregões ou com salto no período.
    volatility_pct: str | None


class PriceTrendsOut(BaseModel):
    currency: Currency
    quotes_requested: bool
    days: int
    items: list[AssetTrendOut]


class PriceRangesOut(BaseModel):
    currency: Currency
    quotes_requested: bool
    items: list[AssetRangesOut]


def _plain(value: Decimal | None) -> str | None:
    return None if value is None else plain(value)


def _window(window: WindowRange, change: Decimal | None) -> WindowOut:
    return WindowOut(
        days=window.days,
        average=_plain(window.average),
        low=_plain(window.low),
        low_date=window.low_date,
        high=_plain(window.high),
        high_date=window.high_date,
        sessions=window.sessions,
        change_pct=None if change is None else str(change),
        unavailable=None if window.unavailable is None else window.unavailable.value,
    )


@contextmanager
def _guarded(gate: ReportGate, user_id: UUID, what: str) -> Iterator[None]:
    """Uma conta por pessoa de cada vez e os erros do cálculo em respostas da API."""
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, f"{what} já está em andamento."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except cases.TooManyRangeAssetsError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar os preços com os dados salvos.",
        ) from None


@router.get("/portfolio/price-ranges")
def price_ranges(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_price_ranges_gate)],
    repo: Ledger,
    watch: Watchlist,
    prices: Prices,
    today: Today,
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    currency: Literal["BRL", "USD"] = "BRL",
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> PriceRangesOut:
    """Média e faixa de fechamento de cada ativo nos últimos 30, 60, 90 e 120 dias, 6 e 12 meses."""
    money = Currency(currency)
    if not quotes:
        return PriceRangesOut(currency=money, quotes_requested=False, items=[])
    sources = cases.RangeSources(
        ledger=repo, watchlist=watch, prices=prices, history=history_provider
    )
    with _guarded(gate, user_id, "A faixa de preço"):
        found = cases.load_price_ranges(sources, user_id, currency=money, today=today)
    return PriceRangesOut(
        currency=money,
        quotes_requested=True,
        items=[
            AssetRangesOut(
                ticker=asset.ticker,
                windows=[_window(w, _change(asset.path, w.days)) for w in asset.windows],
                points=_points(asset.path.points),
            )
            for asset in found
        ],
    )


def _change(path: PricePath, days: int) -> Decimal | None:
    return next((c.change_pct for c in path.changes if c.days == days), None)


def _points(points: Sequence[tuple[date, Decimal]]) -> list[PointOut]:
    return [PointOut(date=day, close=plain(close)) for day, close in points]


def _trend(ticker: str, trend: PriceTrend) -> AssetTrendOut:
    last_date, last_close = trend.last
    return AssetTrendOut(
        ticker=ticker,
        last_close=plain(last_close),
        last_date=last_date,
        changes=[
            ChangeOut(
                days=change.days,
                change_pct=None if change.change_pct is None else str(change.change_pct),
                since=change.since,
                unavailable=None if change.unavailable is None else change.unavailable.value,
            )
            for change in trend.changes
        ],
        points=_points(trend.points),
        volatility_pct=None if trend.volatility is None else str(trend.volatility),
    )


@router.get("/portfolio/price-trends")
def price_trends(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_price_ranges_gate)],
    repo: Ledger,
    prices: Prices,
    today: Today,
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    currency: Literal["BRL", "USD"] = "BRL",
    days: ChartDays = ChartDays.MONTH,
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> PriceTrendsOut:
    """Variação do preço de cada ativo aberto e os pontos do gráfico pequeno."""
    money = Currency(currency)
    found: dict[str, PriceTrend] = {}
    if quotes:
        with _guarded(gate, user_id, "A busca dos gráficos de preço"):
            found = load_price_trends(
                repo,
                prices,
                history_provider,
                user_id,
                currency=money,
                chart=days.value,
                today=today,
            )
    return PriceTrendsOut(
        currency=money,
        quotes_requested=quotes,
        days=days.value,
        items=[_trend(ticker, trend) for ticker, trend in found.items()],
    )
