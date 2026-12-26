"""Como a carteira mudou: `GET /portfolio/snapshot?day=`, a foto numa data passada ao lado
da de hoje, pela mesma base da evolução (ledger e fechamentos públicos)."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
    PriceHistoryRepository,
)
from carteira.api.custom_class_out import CustomClassRef, custom_ref
from carteira.api.deps import (
    CurrentUserId,
    Today,
    assets,
    ledger,
    price_history,
    require_web_client,
)
from carteira.api.deps import income as income_repository
from carteira.api.formatting import money_out, plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_snapshot_gate
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.application import value_history as value_history_cases
from carteira.domain.errors import DomainError
from carteira.domain.market import PriceHistoryProvider, QuoteProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.snapshot import Holding

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])


class HoldingOnDayOut(BaseModel):
    quantity: str
    value: str
    # Sem preço nessa data: o valor é o custo.
    at_cost: bool


class SnapshotAssetOut(BaseModel):
    ticker: str
    asset_class: str
    custom_class: CustomClassRef | None = None
    then: HoldingOnDayOut
    now: HoldingOnDayOut


class SnapshotOut(BaseModel):
    currency: str
    quotes_requested: bool
    day: date
    today: date
    assets: list[SnapshotAssetOut]


def _out(holding: Holding) -> HoldingOnDayOut:
    return HoldingOnDayOut(
        quantity=plain(holding.quantity), value=money_out(holding.value), at_cost=holding.at_cost
    )


@router.get("/portfolio/snapshot")
def portfolio_snapshot(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_snapshot_gate)],
    repo: Annotated[LedgerRepository, Depends(ledger)],
    asset_repo: Annotated[AssetRepository, Depends(assets)],
    income: Annotated[IncomeRepository, Depends(income_repository)],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    today: Today,
    quote_provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    day: Annotated[date, Query(description="Data da foto, anterior a hoje")],
    currency: Literal["BRL", "USD"] = "BRL",
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> SnapshotOut:
    """Quantidade e valor de cada ativo no fim de `day` e hoje. Uma por pessoa de cada
    vez; sem `quotes=true`, vale o custo."""
    if not date(1900, 1, 1) <= day < today:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Escolha uma data anterior a hoje."
        )
    money = Currency(currency)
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
            rows = value_history_cases.load_snapshot(
                sources, user_id, currency=money, day=day, today=today
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A comparação já está sendo montada. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except value_history_cases.TooManyAssetsError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar a comparação com os dados salvos.",
        ) from None
    return SnapshotOut(
        currency=money,
        quotes_requested=quotes,
        day=day,
        today=today,
        assets=[
            SnapshotAssetOut(
                ticker=r.row.ticker,
                asset_class=r.asset_class.value,
                custom_class=custom_ref(r.asset_class),
                then=_out(r.row.then),
                now=_out(r.row.now),
            )
            for r in rows
        ],
    )
