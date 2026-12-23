"""Faixa de preço (média, mínima e máxima de 30, 60, 90 e 120 dias) para a tela Oportunidades.

- `GET /portfolio/price-ranges?currency=BRL|USD&quotes=true`: os ativos abertos na carteira em
  uso e os da lista de acompanhamento, na moeda pedida, com uma faixa por janela. Sempre com o
  header anti-CSRF e uma conta por pessoa de cada vez.
- Só com `quotes=true` (o opt-in de cotações) o cache de fechamentos é lido e completado, e só
  os códigos vão ao provedor; sem ele a lista vem vazia e nem o cache é tocado (a resposta não
  revela que ativos outra pessoa da instalação já consultou).
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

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
from carteira.domain.errors import DomainError
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.price_range import WindowRange

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Watchlist = Annotated[WatchlistRepository, Depends(watchlist)]
Prices = Annotated[PriceHistoryRepository, Depends(price_history)]


class WindowOut(BaseModel):
    days: int
    # Média, mínima e máxima dos fechamentos da janela; nulos quando a janela é recusada.
    average: str | None
    low: str | None
    low_date: date | None
    high: str | None
    high_date: date | None
    sessions: int
    # Por que a janela não tem número: sem pregão na janela, histórico mais curto que ela, ou
    # um salto de 30% ou mais num pregão (possível desdobramento ou grupamento).
    unavailable: Literal["no_data", "short_history", "possible_split"] | None


class AssetRangesOut(BaseModel):
    ticker: str
    windows: list[WindowOut]


class PriceRangesOut(BaseModel):
    currency: Currency
    quotes_requested: bool
    items: list[AssetRangesOut]


def _plain(value: Decimal | None) -> str | None:
    return None if value is None else plain(value)


def _window(window: WindowRange) -> WindowOut:
    return WindowOut(
        days=window.days,
        average=_plain(window.average),
        low=_plain(window.low),
        low_date=window.low_date,
        high=_plain(window.high),
        high_date=window.high_date,
        sessions=window.sessions,
        unavailable=None if window.unavailable is None else window.unavailable.value,
    )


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
    """Média e faixa de fechamento dos últimos 30, 60, 90 e 120 dias de cada ativo."""
    money = Currency(currency)
    if not quotes:
        return PriceRangesOut(currency=money, quotes_requested=False, items=[])
    sources = cases.RangeSources(
        ledger=repo, watchlist=watch, prices=prices, history=history_provider
    )
    try:
        with gate.slot(user_id):
            found = cases.load_price_ranges(sources, user_id, currency=money, today=today)
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A faixa de preço já está sendo montada."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except cases.TooManyRangeAssetsError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar a faixa de preço com os dados salvos.",
        ) from None
    return PriceRangesOut(
        currency=money,
        quotes_requested=True,
        items=[
            AssetRangesOut(ticker=asset.ticker, windows=[_window(w) for w in asset.windows])
            for asset in found
        ],
    )
