"""Ganho do ativo e ganho do dólar (ideia H6).

- `GET /portfolio/dollar-cost`: o custo de cada posição em dólar, nas duas moedas, com cada
  compra pela PTAX de venda do dia. A tela divide o ganho com o preço e o dólar de hoje. Só
  leitura e só da carteira em uso; para o Banco Central vão o código da série e as datas.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.api.deps import (
    CurrentUserId,
    Today,
    get_ptax_provider,
    ledger,
    require_web_client,
)
from carteira.api.formatting import money_out
from carteira.application import foreign_tax as cases
from carteira.domain.errors import DomainError
from carteira.domain.market import UsdRateProvider
from carteira.domain.tax.foreign import MissingRateError

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])


class DollarCostOut(BaseModel):
    ticker: str
    cost_usd: str
    cost_brl: str
    cost_pending: bool


class DollarCostsOut(BaseModel):
    items: list[DollarCostOut]
    unavailable: str | None  # por que não deu para converter (sem PTAX)


@router.get("/portfolio/dollar-cost")
def dollar_cost(
    user_id: CurrentUserId,
    repo: Annotated[LedgerRepository, Depends(ledger)],
    sell: Annotated[UsdRateProvider | None, Depends(get_ptax_provider)],
    today: Today,
) -> DollarCostsOut:
    if sell is None:
        return DollarCostsOut(items=[], unavailable=cases.RATES_OFF)
    try:
        found = cases.costs_in_dollar(repo, user_id, sell, today)
    except MissingRateError as missing:
        return DollarCostsOut(items=[], unavailable=str(missing))
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível converter os custos com os dados salvos.",
        ) from None
    return DollarCostsOut(
        items=[
            DollarCostOut(
                ticker=item.ticker,
                cost_usd=money_out(item.cost.usd),
                cost_brl=money_out(item.cost.brl),
                cost_pending=item.cost_pending,
            )
            for item in found
        ],
        unavailable=None,
    )
