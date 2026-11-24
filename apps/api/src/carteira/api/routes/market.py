"""Indicadores do mercado para a visão geral (câmbio, índices, commodities, cripto).

- `GET /market/indicators`: lista fixa do servidor (`application/market.py`); nada da
  pessoa nem da requisição vai ao provedor. Exige login e **sempre** o header
  anti-CSRF, porque dispara chamada a terceiro; a web só chama com as cotações ligadas.
- `GET /market/close`: fechamento público de um ativo numa data (sugestão do preço no
  lançamento manual). Lê o cache global de fechamentos; com `fetch=true` (anti-CSRF),
  completa o cache no provedor, que recebe só o código do ativo.
"""

import datetime as dt
import re
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import PriceHistoryRepository
from carteira.api.deps import (
    CurrentUserId,
    Today,
    logged_in_user_id,
    price_history,
    require_web_client,
)
from carteira.api.routes.portfolio import get_history_provider, yahoo_provider
from carteira.application.market import IndicatorValue, market_indicators
from carteira.application.price_history import close_on
from carteira.domain.market import MarketIndicatorProvider, PriceHistoryProvider
from carteira.domain.money import Currency

router = APIRouter(prefix="/market", tags=["mercado"])
_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")


class IndicatorOut(BaseModel):
    key: str
    label: str
    kind: str
    unit: str
    # String decimal: 4 casas para câmbio, 2 para o resto; `None` sem cotação.
    value: str | None
    day_change_pct: str | None
    as_of: dt.datetime | None


class MarketOut(BaseModel):
    items: list[IndicatorOut]


def get_market_provider() -> MarketIndicatorProvider:
    """O mesmo Yahoo das cotações (cache compartilhado, executor próprio dos indicadores;
    substituível nos testes)."""
    return yahoo_provider()


def _out(item: IndicatorValue) -> IndicatorOut:
    indicator = item.indicator
    return IndicatorOut(
        key=indicator.key,
        label=indicator.label,
        kind=indicator.kind.value,
        unit=indicator.unit,
        value=None if item.value is None else str(item.value),
        day_change_pct=None if item.day_change_pct is None else str(item.day_change_pct),
        as_of=item.as_of,
    )


@router.get(
    "/indicators",
    dependencies=[Depends(require_web_client), Depends(logged_in_user_id)],
)
def indicators(
    provider: Annotated[MarketIndicatorProvider, Depends(get_market_provider)],
) -> MarketOut:
    return MarketOut(items=[_out(item) for item in market_indicators(provider)])


def _price(value: Decimal) -> str:
    """Preço como no pregão: ao menos 2 casas, sem zeros sobrando além delas."""
    plain = value.normalize()
    exponent = plain.as_tuple().exponent
    many = isinstance(exponent, int) and exponent < -2  # noqa: PLR2004 - centavos
    return format(plain if many else value.quantize(Decimal("0.01")), "f")


class CloseOut(BaseModel):
    ticker: str
    currency: str
    date: dt.date
    # String decimal; `None` quando não há fechamento até 10 dias antes da data.
    close: str | None
    # O pregão de onde veio o preço (o próprio dia ou o último antes dele).
    close_date: dt.date | None


@router.get("/close")
def close(
    *,
    _: CurrentUserId,
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    history: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    current: Today,
    ticker: Annotated[str, Query(max_length=12)],
    day: Annotated[dt.date, Query(alias="date")],
    currency: Literal["BRL", "USD"] = "BRL",
    fetch: bool = False,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> CloseOut:
    """Fechamento do ativo na data, ou do último pregão antes dela; para sugerir o preço
    no lançamento manual (a pessoa pode trocar). Sem `fetch`, só o que já está no cache."""
    code = ticker.strip().upper()
    if not _TICKER.fullmatch(code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Código de ativo inválido.")
    if day > current:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data não pode ser futura.")
    if fetch:
        require_web_client(x_carteira_client, sec_fetch_site)
    money = Currency(currency)
    found = close_on(
        prices,
        history if fetch else None,
        ticker=code,
        currency=money,
        day=day,
        today=current,
    )
    return CloseOut(
        ticker=code,
        currency=money.value,
        date=day,
        close=None if found is None else _price(found[1]),
        close_date=None if found is None else found[0],
    )
