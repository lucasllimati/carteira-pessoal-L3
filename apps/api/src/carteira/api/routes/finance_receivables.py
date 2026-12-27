"""A receber em Finanças, sempre da pessoa da sessão.

- `GET /finance/receivables`: o que falta receber (gastos divididos e avulsos) e o que já veio.
- `POST /finance/receivables`, `PUT`/`DELETE /finance/receivables/{id}`: quem, quanto e quando
  lembrar.
- `PUT`/`DELETE /finance/receivables/{id}/received`: já recebi (com a entrada, se houver), e
  desfazer.
- `PUT`/`DELETE /finance/receivables/{id}/given-up`: desisti de receber, e desfazer.

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import (
    CreatedOut,
    Fin,
    TransactionOut,
    finance_errors,
    transaction_out,
)
from carteira.application.finance import receivables as cases

router = APIRouter(
    prefix="/finance/receivables",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)


class ReceivableIn(BaseModel):
    who: str = Field(min_length=1, max_length=cases.MAX_WHO)
    note: Annotated[str, Field(max_length=cases.MAX_NOTE)] | None = None
    # Só no avulso: no gasto dividido, vale o que falta dele.
    amount: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)] | None = None
    remind_on: date = Field(ge=date(2000, 1, 1), le=date(2099, 12, 31))
    monthly: bool = False

    def to_input(self) -> cases.ReceivableInput:
        return cases.ReceivableInput(self.who, self.note, self.amount, self.remind_on, self.monthly)


class ReceivableNewIn(ReceivableIn):
    expense_id: uuid.UUID | None = None


class ReceivableItemOut(BaseModel):
    # Nulo: gasto dividido ainda sem lembrete.
    id: uuid.UUID | None
    who: str | None
    note: str | None
    amount: str
    currency: str
    remind_on: date | None
    monthly: bool
    settled_on: date | None
    expense: TransactionOut | None
    since: date  # desde quando a pessoa está sem o dinheiro
    given_up_on: date | None
    payment: TransactionOut | None  # a entrada que parece ser o pagamento


class ReceivedIn(BaseModel):
    income_id: uuid.UUID | None = None


class ReceivablesOut(BaseModel):
    given_up: list[ReceivableItemOut]  # os deste ano
    open: list[ReceivableItemOut]
    received: list[ReceivableItemOut]


def _out(item: cases.ReceivableView) -> ReceivableItemOut:
    return ReceivableItemOut(
        id=item.id,
        who=item.who,
        note=item.note,
        amount=f"{item.amount:.2f}",
        currency=item.currency.value,
        remind_on=item.remind_on,
        monthly=item.monthly,
        settled_on=item.settled_on,
        expense=transaction_out(item.expense) if item.expense else None,
        since=item.since,
        given_up_on=item.given_up_on,
        payment=transaction_out(item.payment) if item.payment else None,
    )


@router.get("")
def list_receivables(fin: Fin, today: Today) -> ReceivablesOut:
    with finance_errors():
        found = cases.list_receivables(fin, today)
    return ReceivablesOut(
        given_up=[_out(item) for item in found.given_up],
        open=[_out(item) for item in found.open],
        received=[_out(item) for item in found.received],
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_receivable(body: ReceivableNewIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=cases.create_receivable(fin, body.to_input(), body.expense_id))


@router.put("/{receivable_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_receivable(receivable_id: uuid.UUID, body: ReceivableIn, fin: Fin) -> Response:
    with finance_errors():
        cases.update_receivable(fin, receivable_id, body.to_input())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{receivable_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_receivable(receivable_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.delete_receivable(fin, receivable_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{receivable_id}/received", status_code=status.HTTP_204_NO_CONTENT)
def receive(
    receivable_id: uuid.UUID, fin: Fin, today: Today, body: ReceivedIn | None = None
) -> Response:
    with finance_errors():
        cases.receive(fin, receivable_id, today, body.income_id if body else None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{receivable_id}/received", status_code=status.HTTP_204_NO_CONTENT)
def reopen(receivable_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.reopen(fin, receivable_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{receivable_id}/given-up", status_code=status.HTTP_204_NO_CONTENT)
def give_up(receivable_id: uuid.UUID, fin: Fin, today: Today) -> Response:
    with finance_errors():
        cases.give_up(fin, receivable_id, today)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{receivable_id}/given-up", status_code=status.HTTP_204_NO_CONTENT)
def resume(receivable_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.resume(fin, receivable_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
