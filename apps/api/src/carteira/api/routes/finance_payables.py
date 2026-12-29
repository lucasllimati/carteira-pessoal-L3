"""A pagar em Finanças: o que a pessoa deve a alguém, sempre da pessoa da sessão.

- `GET /finance/payables`: o que falta pagar e os últimos pagos.
- `POST /finance/payables`, `PUT`/`DELETE /finance/payables/{id}`: a quem, quanto e quando lembrar.
- `PUT`/`DELETE /finance/payables/{id}/paid`: já paguei (com o lançamento, se houver), e desfazer.
- `GET /finance/payables/entries`: as saídas que podem ter pago, de qualquer mês.

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import (
    CreatedOut,
    Fin,
    Gate,
    TransactionOut,
    finance_errors,
    finance_slot,
    transaction_out,
)
from carteira.application.finance import payables as cases

router = APIRouter(
    prefix="/finance/payables",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)

_NO_CONTENT = status.HTTP_204_NO_CONTENT
Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2099, 12, 31))]


class PayableIn(BaseModel):
    who: str = Field(min_length=1, max_length=cases.MAX_WHO)
    note: Annotated[str, Field(max_length=cases.MAX_NOTE)] | None = None
    amount: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)]
    bought_on: Day | None = None
    remind_on: Day | None = None
    method: cases.Method | None = None

    def to_input(self) -> cases.PayableInput:
        return cases.PayableInput(**self.model_dump())


class PayableOut(BaseModel):
    id: uuid.UUID
    who: str
    note: str | None
    amount: str
    bought_on: date | None
    remind_on: date | None
    paid_on: date | None
    payment: TransactionOut | None
    method: str | None  # como vai pagar ou pagou


class PayablesOut(BaseModel):
    open: list[PayableOut]
    paid: list[PayableOut]


class PaidIn(BaseModel):
    payment_id: uuid.UUID | None = None
    method: cases.Method | None = None


def payable_out(item: cases.PayableView) -> PayableOut:
    return PayableOut(
        id=item.id,
        who=item.who,
        note=item.note,
        amount=f"{item.amount:.2f}",
        bought_on=item.bought_on,
        remind_on=item.remind_on,
        paid_on=item.paid_on,
        payment=transaction_out(item.payment) if item.payment else None,
        method=item.method,
    )


@router.get("")
def list_payables(fin: Fin) -> PayablesOut:
    with finance_errors():
        found = cases.list_payables(fin)
    return PayablesOut(
        open=[payable_out(item) for item in found.open],
        paid=[payable_out(item) for item in found.paid],
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_payable(body: PayableIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=cases.create_payable(fin, body.to_input()))


@router.get("/entries")
def payment_entries(
    *,
    fin: Fin,
    gate: Gate,
    amount: Annotated[Decimal, Query(gt=0, max_digits=15, decimal_places=2)],
    near: date,
    search: Annotated[str, Query(max_length=60)] = "",
) -> list[TransactionOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = cases.entries_to_pay(fin, amount=amount, near=near, search=search)
    return [transaction_out(item) for item in found]


@router.put("/{payable_id}", status_code=_NO_CONTENT)
def update_payable(payable_id: uuid.UUID, body: PayableIn, fin: Fin) -> Response:
    with finance_errors():
        cases.update_payable(fin, payable_id, body.to_input())
    return Response(status_code=_NO_CONTENT)


@router.delete("/{payable_id}", status_code=_NO_CONTENT)
def delete_payable(payable_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.delete_payable(fin, payable_id)
    return Response(status_code=_NO_CONTENT)


@router.put("/{payable_id}/paid", status_code=_NO_CONTENT)
def mark_paid(payable_id: uuid.UUID, body: PaidIn, fin: Fin, today: Today) -> Response:
    with finance_errors():
        cases.pay(fin, payable_id, body.payment_id, today, body.method)
    return Response(status_code=_NO_CONTENT)


@router.delete("/{payable_id}/paid", status_code=_NO_CONTENT)
def unmark_paid(payable_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.reopen(fin, payable_id)
    return Response(status_code=_NO_CONTENT)
