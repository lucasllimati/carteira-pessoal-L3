"""Teto por etiqueta (ideia K8), sempre da pessoa da sessão.

- `GET /finance/tag-limits`: cada teto e quanto já foi gasto no período dele.
- `PUT /finance/tag-limits`: cria ou troca o teto da etiqueta.
- `DELETE /finance/tag-limits/{id}`: teto de outra pessoa = 404.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import Fin, finance_errors
from carteira.application.finance import tag_limits as cases

router = APIRouter(
    prefix="/finance/tag-limits", tags=["finanças"], dependencies=[Depends(require_web_client)]
)
Day = Annotated[date | None, Field(ge=date(1971, 1, 1), le=date(2100, 12, 31))]


class TagLimitIn(BaseModel):
    tag: str = Field(min_length=1, max_length=60)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    starts_on: Day = None
    ends_on: Day = None


class OwedOut(BaseModel):
    who: str | None  # nulo: gasto dividido sem dizer com quem
    amount: str


class TagLimitOut(BaseModel):
    id: uuid.UUID
    tag: str
    amount: str
    starts_on: date | None
    ends_on: date | None
    spent: str
    left: str
    owed: list[OwedOut]


@router.get("")
def list_limits(fin: Fin, today: Today) -> list[TagLimitOut]:
    return [
        TagLimitOut(
            id=item.id,
            tag=item.tag,
            amount=f"{item.amount:.2f}",
            starts_on=item.starts_on,
            ends_on=item.ends_on,
            spent=f"{item.spent:.2f}",
            left=f"{item.left:.2f}",
            owed=[OwedOut(who=one.who, amount=f"{one.amount:.2f}") for one in item.owed],
        )
        for item in cases.list_limits(fin, today)
    ]


@router.put("", status_code=status.HTTP_204_NO_CONTENT)
def save_limit(body: TagLimitIn, fin: Fin) -> Response:
    with finance_errors():
        cases.save_limit(fin, body.tag, body.amount, body.starts_on, body.ends_on)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{limit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_limit(limit_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.delete_limit(fin, limit_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
