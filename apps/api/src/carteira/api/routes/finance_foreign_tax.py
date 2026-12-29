"""O IOF junto da compra no exterior, sempre da pessoa da sessão.

- `GET /finance/foreign-tax?month=AAAA-MM`: cada IOF do mês com a compra que o causou.
- `POST /finance/foreign-tax`: põe junto (`together`) ou só marca como conferido.

De outra pessoa, ou o que não é mais par = 409. Anti-CSRF no roteador inteiro.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import require_web_client
from carteira.api.routes.finance import (
    Fin,
    Gate,
    TransactionOut,
    calendar_month,
    finance_errors,
    finance_slot,
    transaction_out,
)
from carteira.application.finance.foreign_tax import answer_foreign_tax, foreign_taxes

router = APIRouter(
    prefix="/finance/foreign-tax",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)
_MONTH = r"^\d{4}-\d{2}$"


class ForeignTaxOut(BaseModel):
    tax: TransactionOut
    purchase: TransactionOut


class ForeignTaxIn(BaseModel):
    month: str = Field(pattern=_MONTH)
    tax_id: uuid.UUID
    together: bool


@router.get("")
def list_foreign_taxes(
    fin: Fin, gate: Gate, month: Annotated[str, Query(pattern=_MONTH)]
) -> list[ForeignTaxOut]:
    period = calendar_month(month)
    with finance_slot(gate, fin.user_id), finance_errors():
        found = foreign_taxes(fin, period)
    return [
        ForeignTaxOut(tax=transaction_out(one.tax), purchase=transaction_out(one.purchase))
        for one in found
    ]


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
def answer(body: ForeignTaxIn, fin: Fin, gate: Gate) -> Response:
    period = calendar_month(body.month)
    with finance_slot(gate, fin.user_id), finance_errors():
        answer_foreign_tax(fin, period, body.tax_id, together=body.together)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
