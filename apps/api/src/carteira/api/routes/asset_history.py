"""Histórico de um ativo (central de inconsistências → "Ver tudo do ativo").

- `GET /portfolio/assets/{ticker}/history`: tudo o que a carteira em uso considera do
  ativo, em ordem: compras, vendas e eventos com a posição e o preço médio depois de cada
  um (a venda com o resultado) e os proventos com a quantidade paga ao lado da que a
  carteira tinha. Sempre da pessoa da sessão; ativo sem nada nesta carteira = 404.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import (
    AssetGroupRepository,
    CorporateEventRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.api.deps import CurrentUserId, asset_groups, events, income, ledger
from carteira.api.formatting import money_out, plain
from carteira.application import asset_history as cases
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.money import Money
from carteira.domain.portfolio.asset_history import StepKind

router = APIRouter(tags=["histórico do ativo"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Events = Annotated[CorporateEventRepository, Depends(events)]
Income = Annotated[IncomeRepository, Depends(income)]
Groups = Annotated[AssetGroupRepository, Depends(asset_groups)]


class NoteOut(BaseModel):
    """A nota de corretagem da negociação: o custo total e o rateio pelo valor."""

    number: str
    trade_date: date
    costs: str
    operations: int


class HistoryRowOut(BaseModel):
    id: uuid.UUID
    day: date
    # buy, sell, split, reverse_split, bonus, subscription ou income
    kind: str
    source: str  # import, manual, note ou auto (provento estimado)
    # No provento, a quantidade gravada (null quando o provento não tem).
    quantity: str | None
    held: str  # posição depois; no provento, a da data comparada (`held_on`)
    currency: str
    unit_price: str | None
    amount: str | None
    fees: str | None
    average: str | None
    result: str | None
    cost_pending: bool
    income_kind: str | None
    held_on: date | None
    code: str | None = None  # provento de um recibo ou direito ligado (HGLG13)
    note: NoteOut | None = None
    institution: str | None = None  # a corretora da compra ou venda


def _money(value: Money | None) -> str | None:
    return None if value is None else money_out(value)


def _price(value: Money | None) -> str | None:
    return None if value is None else plain(value.amount)


@router.get("/portfolio/assets/{ticker}/history")
def asset_history(  # noqa: PLR0917 - código, sessão e repositórios injetados
    ticker: Annotated[str, Path(min_length=1, max_length=12)],
    user_id: CurrentUserId,
    repo: Ledger,
    events_repo: Events,
    income_repo: Income,
    groups: Groups,
) -> list[HistoryRowOut]:
    try:
        code = normalize_ticker(ticker)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    try:
        items = cases.load_asset_history(repo, events_repo, income_repo, user_id, code, groups)
    except cases.AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar o histórico com os dados salvos.",
        ) from None
    return [_out(item) for item in items]


def _out(item: cases.HistoryItem) -> HistoryRowOut:
    row = item.row
    currency = row.amount or row.unit_price or row.average or row.fees
    unknown = row.kind is StepKind.INCOME and not row.quantity
    return HistoryRowOut(
        id=item.id,
        day=row.day,
        kind=row.kind.value,
        source=item.source,
        quantity=None if unknown else plain(row.quantity),
        held=plain(row.held),
        currency=currency.currency.value if currency is not None else "BRL",
        unit_price=_price(row.unit_price),
        amount=_money(row.amount),
        fees=_money(row.fees),
        average=_price(row.average),
        result=_money(row.result),
        cost_pending=row.cost_pending,
        income_kind=row.income_kind,
        held_on=row.held_on,
        code=row.code,
        note=None
        if item.note is None
        else NoteOut(
            number=item.note.number,
            trade_date=item.note.trade_date,
            costs=f"{item.note.costs:.2f}",
            operations=item.note.operations,
        ),
        institution=item.institution,
    )
