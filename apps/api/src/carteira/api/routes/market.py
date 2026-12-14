"""Indicadores do mercado para a visão geral (câmbio, índices, commodities, cripto).

- `GET /market/indicators`: lista fixa do servidor (`application/market.py`); nada da
  pessoa nem da requisição vai ao provedor. Exige login e **sempre** o header
  anti-CSRF, porque dispara chamada a terceiro; a web só chama com as cotações ligadas.
- `GET /market/close`: fechamento público de um ativo numa data (sugestão do preço no
  lançamento manual). Sempre busca no provedor (só o código do ativo sai) e por isso
  exige o header anti-CSRF; a web só chama com as cotações ligadas ou num clique. Sem
  a busca o cache global nunca é lido (ninguém descobre o que outra pessoa consultou).
  Limite por pessoa: uma de cada vez e 20 por minuto (429).
- `GET /market/premises`: CDI recente anualizado e IPCA de 12 meses (Banco Central, as
  mesmas contas da marcação na curva), ponto de partida do simulador. Exige login e o
  header anti-CSRF (pode disparar chamada ao Banco Central); não lê nem devolve nada da
  pessoa. Com BENCHMARKS_ENABLED=false, tudo `null`.
"""

import datetime as dt
import re
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import IndexRateRepository, PriceHistoryRepository
from carteira.api.close_limit import (
    CloseLookupBusyError,
    CloseLookupLimiter,
    get_close_limiter,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    get_inflation_provider,
    get_ptax_provider,
    get_rate_provider,
    index_rates,
    logged_in_user_id,
    price_history,
    require_web_client,
)
from carteira.api.routes.holdings import PremisesOut, premises_out, rates_for
from carteira.api.routes.portfolio import get_history_provider, yahoo_provider
from carteira.application import fixed_income as curve
from carteira.application.market import IndicatorValue, latest_usd_rate, market_indicators
from carteira.application.price_history import HISTORY_START, close_on
from carteira.domain.benchmark import RateProvider
from carteira.domain.market import (
    MarketIndicatorProvider,
    PriceHistoryProvider,
    UsdRateProvider,
)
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


class PtaxOut(BaseModel):
    # Reais por dólar (venda), como o Banco Central publica; nulos sem dado.
    rate: str | None
    date: dt.date | None


@router.get("/ptax", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)])
def ptax(
    provider: Annotated[UsdRateProvider | None, Depends(get_ptax_provider)], current: Today
) -> PtaxOut:
    """PTAX de venda mais recente (ADR 0016). Sai só o código da série e o intervalo de
    datas; nada da pessoa."""
    found = latest_usd_rate(provider, current)
    if found is None:
        return PtaxOut(rate=None, date=None)
    return PtaxOut(rate=format(found[1], "f"), date=found[0])


_CENT = Decimal("0.01")
_SUB_CENT = Decimal("0.0001")


def _price(value: Decimal) -> str:
    """Preço como no pregão (o provedor manda 10,47999954): 2 casas a partir de R$ 1 e 4
    abaixo disso, arredondado com HALF_EVEN. É o valor que vai para o campo do lançamento."""
    step = _CENT if abs(value) >= 1 else _SUB_CENT
    return format(value.quantize(step, rounding=ROUND_HALF_EVEN), "f")


class CloseOut(BaseModel):
    ticker: str
    currency: str
    date: dt.date
    # String decimal; `None` quando não há fechamento até 10 dias antes da data (ou o
    # provedor não respondeu).
    close: str | None
    # O pregão de onde veio o preço (o próprio dia ou o último antes dele).
    close_date: dt.date | None


@router.get("/close", dependencies=[Depends(require_web_client)])
def close(
    *,
    user_id: CurrentUserId,
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    history: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    limiter: Annotated[CloseLookupLimiter, Depends(get_close_limiter)],
    current: Today,
    ticker: Annotated[str, Query(max_length=12)],
    day: Annotated[dt.date, Query(alias="date")],
    currency: Literal["BRL", "USD"] = "BRL",
) -> CloseOut:
    """Fechamento do ativo na data, ou do último pregão antes dela, para sugerir o preço
    no lançamento manual (a pessoa pode trocar). Sempre busca no provedor."""
    code = ticker.strip().upper()
    if not _TICKER.fullmatch(code):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Código de ativo inválido.")
    if day > current:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data não pode ser futura.")
    if day < HISTORY_START:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Fechamentos só a partir de {HISTORY_START:%d/%m/%Y}.",
        )
    money = Currency(currency)
    try:
        with limiter.slot(user_id):
            found = close_on(prices, history, ticker=code, currency=money, day=day, today=current)
    except CloseLookupBusyError:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas buscas de fechamento seguidas. Aguarde um minuto.",
        ) from None
    return CloseOut(
        ticker=code,
        currency=money.value,
        date=day,
        close=None if found is None else _price(found[1]),
        close_date=None if found is None else found[0],
    )


@router.get("/premises", dependencies=[Depends(require_web_client), Depends(logged_in_user_id)])
def premises(
    today: Today,
    rate_repo: Annotated[IndexRateRepository, Depends(index_rates)],
    provider: Annotated[RateProvider | None, Depends(get_rate_provider)],
    ipca: Annotated[curve.InflationProvider | None, Depends(get_inflation_provider)],
) -> PremisesOut:
    found = curve.market_premises(rates_for(rate_repo, provider, today), ipca, today)
    return premises_out(found) or PremisesOut(
        cdi_annual_pct=None, cdi_days=0, ipca_12m_pct=None, ipca_until=None
    )
