"""Direitos e recibos de subscrição (ADR 0030).

- `GET /portfolio/rights`: a posição de cada direito ou recibo da carteira em uso, com os
  movimentos do extrato da B3. Fica fora do ledger: não entra em preço médio, alocação nem
  imposto. Sempre da pessoa da sessão; sem nada, lista vazia.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import (
    CorporateEventRepository,
    SubscriptionRightsRepository,
)
from carteira.api.deps import CurrentUserId, events, subscription_rights
from carteira.api.formatting import money_out, plain
from carteira.application.subscription_rights import load_rights
from carteira.domain.money import Money
from carteira.domain.portfolio.rights import RightsPosition

router = APIRouter(tags=["direitos de subscrição"])
Rights = Annotated[SubscriptionRightsRepository, Depends(subscription_rights)]
Events = Annotated[CorporateEventRepository, Depends(events)]


class RightsMoveOut(BaseModel):
    day: date
    # received, bought, sold, exercised, lapsed, receipt ou converted
    kind: str
    quantity: str
    unit_price: str | None


class RightsPositionOut(BaseModel):
    ticker: str
    kind: Literal["right", "receipt"]
    main_ticker: str | None
    quantity: str
    received: str
    exercised: str
    lapsed: str
    converted: str
    converted_on: date | None
    bought: str | None  # pago em compras de direitos (quantidade x preço)
    sold: str | None  # recebido nas vendas com preço
    sold_without_price: bool
    moves: list[RightsMoveOut]


def _money(value: Money | None) -> str | None:
    return None if value is None else money_out(value)


def _out(position: RightsPosition) -> RightsPositionOut:
    return RightsPositionOut(
        ticker=position.ticker,
        kind=position.kind,
        main_ticker=position.main_ticker,
        quantity=plain(position.quantity),
        received=plain(position.received),
        exercised=plain(position.exercised),
        lapsed=plain(position.lapsed),
        converted=plain(position.converted),
        converted_on=position.converted_on,
        bought=_money(position.bought),
        sold=_money(position.sold),
        sold_without_price=position.sold_without_price,
        moves=[
            RightsMoveOut(
                day=move.day,
                kind=move.kind.value,
                quantity=plain(move.quantity),
                unit_price=None if move.unit_price is None else plain(move.unit_price.amount),
            )
            for move in position.moves
        ],
    )


@router.get("/portfolio/rights")
def list_rights(
    user_id: CurrentUserId, rights_repo: Rights, events_repo: Events
) -> list[RightsPositionOut]:
    return [_out(position) for position in load_rights(rights_repo, events_repo, user_id)]
