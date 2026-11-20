"""Indicadores do mercado para a visão geral (câmbio, índices, commodities, cripto).

- `GET /market/indicators`: lista fixa do servidor (`application/market.py`); nada da
  pessoa nem da requisição vai ao provedor. Exige login e **sempre** o header
  anti-CSRF, porque dispara chamada a terceiro; a web só chama com as cotações ligadas.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from carteira.api.deps import logged_in_user_id, require_web_client
from carteira.api.routes.portfolio import yahoo_provider
from carteira.application.market import IndicatorValue, market_indicators
from carteira.domain.market import MarketIndicatorProvider

router = APIRouter(prefix="/market", tags=["mercado"])


class IndicatorOut(BaseModel):
    key: str
    label: str
    kind: str
    unit: str
    # String decimal: 4 casas para câmbio, 2 para o resto; `None` sem cotação.
    value: str | None
    day_change_pct: str | None
    as_of: datetime | None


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
