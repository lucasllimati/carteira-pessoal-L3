"""`GET /market/side-by-side`: ativos quaisquer lado a lado, da carteira ou de fora.

Só preço e proventos públicos: nada da carteira da pessoa entra na conta nem na resposta. Os
códigos vão ao Yahoo, então a tela só pede com as cotações ligadas ou num clique.
"""

import datetime as dt
import uuid
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import PriceHistoryRepository
from carteira.api.deps import Today, logged_in_user_id, price_history, require_web_client
from carteira.api.formatting import plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_side_by_side_gate
from carteira.api.routes.market import get_public_history_provider
from carteira.api.routes.portfolio import get_history_provider
from carteira.application.compared_assets import (
    MAX_SIDE_BY_SIDE,
    SideAsset,
    compared_codes,
    load_side_by_side,
)
from carteira.application.public_history import PublicHistoryProvider
from carteira.domain.errors import DomainError
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.value_history import series_points

router = APIRouter(prefix="/market", tags=["mercado"])


class SideAssetOut(BaseModel):
    code: str
    # Moeda em que o ativo é negociado: vale para o preço e os proventos por ação.
    currency: str
    last_close: str | None
    last_date: dt.date | None
    paid_12m: str | None
    yield_pct: str | None
    # Base 100, um por dia de `days`: com os proventos reinvestidos e só o preço.
    values: list[str | None]
    price_values: list[str | None]
    # % no período; nulo quando o ativo não tem preço no período inteiro.
    total: str | None
    price_total: str | None
    volatility_pct: str | None


class SideBySideOut(BaseModel):
    currency: str
    days: list[dt.date]
    items: list[SideAssetOut]


def _pct(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _index(values: tuple[Decimal | None, ...]) -> list[str | None]:
    return [None if value is None else f"{value:.4f}" for value in values]


def _out(asset: SideAsset) -> SideAssetOut:
    return SideAssetOut(
        code=asset.code,
        currency=asset.currency,
        last_close=None if asset.last is None else plain(asset.last[1]),
        last_date=None if asset.last is None else asset.last[0],
        paid_12m=None if asset.paid is None else plain(asset.paid),
        yield_pct=_pct(asset.dividend_yield),
        values=_index(asset.values),
        price_values=_index(asset.price_values),
        total=_pct(asset.total),
        price_total=_pct(asset.price_total),
        volatility_pct=_pct(asset.volatility),
    )


@router.get("/side-by-side", dependencies=[Depends(require_web_client)])
def side_by_side(
    *,
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    gate: Annotated[ReportGate, Depends(get_side_by_side_gate)],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    history: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    public: Annotated[PublicHistoryProvider, Depends(get_public_history_provider)],
    today: Today,
    code: Annotated[list[str], Query(min_length=1, max_length=MAX_SIDE_BY_SIDE)],
    currency: Literal["BRL", "USD"] = "BRL",
    years: Annotated[int, Query(ge=1, le=5)] = 1,
) -> SideBySideOut:
    """Rentabilidade com e sem proventos, proventos de 12 meses e oscilação de cada código."""
    try:
        codes = compared_codes(code, MAX_SIDE_BY_SIDE)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    days = series_points(today - dt.timedelta(days=365 * years), today)
    try:
        with gate.slot(user_id):
            found = load_side_by_side(
                prices,
                history,
                public,
                codes,
                currency=Currency(currency),
                days=days,
                today=today,
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A comparação já está sendo montada."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Os números do Yahoo não fecham agora. Tente de novo mais tarde.",
        ) from None
    return SideBySideOut(currency=currency, days=days, items=[_out(asset) for asset in found])
