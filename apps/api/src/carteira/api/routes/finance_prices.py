"""Inflação dos preços (ADR 0061), sempre da pessoa da sessão e com o header anti-CSRF.

- `GET /finance/prices`: o IPCA por grupo e a variação com o peso dos gastos da pessoa.
  `official` nulo = o IBGE não respondeu ou os índices estão desligados no servidor.
- `GET /finance/basket`: a cesta fixa, com os preços anotados e o índice mês a mês.
- `PUT /finance/basket`: anota um preço; o mesmo produto e dia troca o valor.
- `DELETE /finance/basket/{id}`: preço de outra pessoa = 404.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.basket import BasketRepository
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    Today,
    audit,
    get_price_group_provider,
    ledger,
    require_web_client,
)
from carteira.api.routes.finance import Fin, finance_errors
from carteira.application.finance import prices as cases
from carteira.domain.finance.price_inflation import GroupPriceProvider, PriceGroup

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])


class GroupOut(BaseModel):
    group: PriceGroup
    month_pct: str
    year_pct: str
    weight: str
    # % do gasto da pessoa neste grupo; nulo = sem gasto.
    own_share: str | None
    categories: list[str]


class PricesOut(BaseModel):
    month: str
    month_pct: str
    year_pct: str
    own_pct: str | None
    # Meses com gasto, de 12, que deram o peso da pessoa.
    own_months: int
    groups: list[GroupOut]


@router.get("/prices")
def prices(
    fin: Fin,
    provider: Annotated[GroupPriceProvider | None, Depends(get_price_group_provider)],
) -> PricesOut | None:
    with finance_errors():
        view = cases.price_view(fin, provider)
    if view.official is None:
        return None
    shares = view.own.shares if view.own else {}
    general = view.official.groups[PriceGroup.GENERAL]
    return PricesOut(
        month=str(view.official.month),
        month_pct=f"{general.month_pct:.2f}",
        year_pct=f"{general.year_pct:.2f}",
        own_pct=None if view.own is None else f"{view.own.pct:.2f}",
        own_months=view.months,
        groups=[
            GroupOut(
                group=group,
                month_pct=f"{found.month_pct:.2f}",
                year_pct=f"{found.year_pct:.2f}",
                weight=f"{found.weight:.1f}",
                own_share=f"{shares[group]:.1f}" if group in shares else None,
                categories=view.categories.get(group, []),
            )
            for group, found in view.official.groups.items()
        ],
    )


class BasketPriceIn(BaseModel):
    item: str = Field(min_length=1, max_length=120)
    on_date: date = Field(ge=date(1994, 7, 1))  # antes do real, o preço não se compara
    price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    quantity: Decimal = Field(gt=0, max_digits=8, decimal_places=3)


class BasketPriceOut(BaseModel):
    id: uuid.UUID
    on_date: date
    price: str


class BasketItemOut(BaseModel):
    name: str
    quantity: str
    prices: list[BasketPriceOut]


class BasketPointOut(BaseModel):
    month: str
    index: str
    cost: str


class BasketOut(BaseModel):
    items: list[BasketItemOut]
    points: list[BasketPointOut]


def _context(
    db: DbSession,
    user_id: CurrentUserId,
    repo: Annotated[LedgerRepository, Depends(ledger)],
    audit_repo: Annotated[AuditRepository, Depends(audit)],
) -> cases.Basket:
    return cases.Basket(BasketRepository(db), repo, audit_repo, user_id)


Context = Annotated[cases.Basket, Depends(_context)]


@router.get("/basket")
def basket(ctx: Context, today: Today) -> BasketOut:
    view = cases.read_basket(ctx, today)
    return BasketOut(
        items=[
            BasketItemOut(
                name=name,
                quantity=format(quantity.normalize(), "f"),
                prices=[
                    BasketPriceOut(id=row.id, on_date=row.on_date, price=f"{row.price:.2f}")
                    for row in rows
                ],
            )
            for name, quantity, rows in view.items
        ],
        points=[
            BasketPointOut(month=str(p.month), index=f"{p.index:.2f}", cost=f"{p.cost:.2f}")
            for p in view.points
        ],
    )


@router.put("/basket", status_code=status.HTTP_204_NO_CONTENT)
def save_price(body: BasketPriceIn, ctx: Context, today: Today) -> Response:
    with finance_errors():
        cases.save_price(
            ctx,
            body.item,
            body.on_date,
            price=body.price,
            quantity=body.quantity,
            today=today,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/basket/{price_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_price(price_id: uuid.UUID, ctx: Context) -> Response:
    try:
        cases.delete_price(ctx, price_id)
    except cases.BasketPriceNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
