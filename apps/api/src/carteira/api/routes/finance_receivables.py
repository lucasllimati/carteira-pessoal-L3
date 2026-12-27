"""A receber em Finanças, sempre da pessoa da sessão.

- `GET /finance/receivables`: o que falta receber (gastos divididos e avulsos) e o que já veio.
- `POST /finance/receivables`, `PUT`/`DELETE /finance/receivables/{id}`: quem, quanto e quando
  lembrar.
- `PUT`/`DELETE /finance/receivables/{id}/received`: já recebi (com a entrada, se houver), e
  desfazer.
- `GET /finance/receivables/entries`: os lançamentos que cabem num avulso (a origem ou o
  pagamento), de qualquer mês.
- `PUT`/`DELETE /finance/receivables/{id}/expense`: liga ao gasto de que veio, e desliga.
- `PUT`/`DELETE /finance/receivables/{id}/given-up`: desisti de receber, e desfazer.

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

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
from carteira.application.finance import receivables as cases

router = APIRouter(
    prefix="/finance/receivables",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)


Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2099, 12, 31))]
EntryAmount = Annotated[Decimal, Query(gt=0, max_digits=15, decimal_places=2)]


class ReceivableIn(BaseModel):
    who: str = Field(min_length=1, max_length=cases.MAX_WHO)
    note: Annotated[str, Field(max_length=cases.MAX_NOTE)] | None = None
    # Só no avulso: no gasto dividido, vale o que falta dele.
    amount: Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)] | None = None
    remind_on: Day
    monthly: bool = False
    details: Annotated[str, Field(max_length=cases.MAX_DETAILS)] | None = None
    lent_on: Day | None = None
    due_on: Day | None = None

    def to_input(self) -> cases.ReceivableInput:
        return cases.ReceivableInput(
            self.who,
            self.note,
            self.amount,
            self.remind_on,
            self.monthly,
            self.details,
            self.lent_on,
            self.due_on,
        )


class ReceivableNewIn(ReceivableIn):
    expense_id: uuid.UUID | None = None  # o lembrete de um gasto já dividido
    origin_id: uuid.UUID | None = None  # o avulso veio deste gasto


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
    details: str | None
    lent_on: date | None
    due_on: date | None
    income: TransactionOut | None  # a entrada que quitou


class ExpenseIn(BaseModel):
    expense_id: uuid.UUID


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
        details=item.details,
        lent_on=item.lent_on,
        due_on=item.due_on,
        income=transaction_out(item.income) if item.income else None,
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
        return CreatedOut(
            id=cases.create_receivable(fin, body.to_input(), body.expense_id, body.origin_id)
        )


@router.get("/entries")
def entries(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    fin: Fin,
    gate: Gate,
    side: Literal["expense", "income"],
    amount: EntryAmount,
    near: date,
    search: Annotated[str, Query(max_length=60)] = "",
) -> list[TransactionOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = cases.entries_to_link(
            fin, paid=side == "income", amount=amount, near=near, search=search
        )
    return [transaction_out(item) for item in found]


@router.put("/{receivable_id}/expense", status_code=status.HTTP_204_NO_CONTENT)
def link_expense(receivable_id: uuid.UUID, body: ExpenseIn, fin: Fin) -> Response:
    with finance_errors():
        cases.link_expense(fin, receivable_id, body.expense_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{receivable_id}/expense", status_code=status.HTTP_204_NO_CONTENT)
def unlink_expense(receivable_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.unlink_expense(fin, receivable_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
