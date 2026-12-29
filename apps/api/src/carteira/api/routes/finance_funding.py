"""De onde saiu o dinheiro de cada gasto (ADR 0052), sempre da pessoa da sessão.

- `GET /finance/funding?month=`: que entrada pagou cada gasto do mês, o que foi guardado e o
  que ficou; e a ordem das rendas.
- `PUT /finance/funding/order`: a ordem das rendas (vazia volta à do app).
- `GET`/`PUT /finance/entries/{id}/paid-by`: a origem de um gasto e a escolha da pessoa.
- `GET`/`PUT /finance/cards/{id}/invoice/paid-by?month=`: a origem da fatura inteira.
- `PUT /finance/incomes/{id}/expenses`: vários gastos de uma renda, ou de um resgate, de uma vez.

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import require_web_client
from carteira.api.routes.finance import (
    Fin,
    TransactionOut,
    calendar_month,
    finance_errors,
    transaction_out,
)
from carteira.application.finance import funding
from carteira.domain.finance.funding import Flow, SourceGroup, SourceKind, TargetKind

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])

_NO_CONTENT = status.HTTP_204_NO_CONTENT


class FlowOut(BaseModel):
    source: SourceKind
    source_id: uuid.UUID | None
    source_category_id: uuid.UUID | None
    target: TargetKind
    target_id: uuid.UUID | None
    target_category_id: uuid.UUID | None
    amount: str
    chosen: bool


class ReturnedOut(BaseModel):
    income_id: uuid.UUID
    expense_id: uuid.UUID
    category_id: uuid.UUID | None
    amount: str


class FundingOut(BaseModel):
    flows: list[FlowOut]
    order: list[uuid.UUID]
    transactions: list[TransactionOut]
    later: str
    returned: list[ReturnedOut]  # o que devolveram dos gastos do mês


class OrderIn(BaseModel):
    category_ids: list[uuid.UUID] = Field(max_length=200)


class PaidByIn(BaseModel):
    income_id: uuid.UUID | None


class ExpensesIn(BaseModel):
    add: list[uuid.UUID] = Field(max_length=500)
    remove: list[uuid.UUID] = Field(max_length=500)


class SourceGroupOut(BaseModel):
    kind: SourceGroup
    ids: list[uuid.UUID]


class PaidByOut(BaseModel):
    chosen_id: uuid.UUID | None
    flows: list[FlowOut]
    options: list[TransactionOut]
    groups: list[SourceGroupOut]
    invoice: str | None


class InvoicePaidByOut(BaseModel):
    chosen_id: uuid.UUID | None
    chosen: int
    purchases: int
    flows: list[FlowOut]
    options: list[TransactionOut]
    groups: list[SourceGroupOut]


type Month = Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]


def _groups_out(groups: funding.Groups) -> list[SourceGroupOut]:
    return [SourceGroupOut(kind=kind, ids=ids) for kind, ids in groups.items()]


def _flow_out(flow: Flow) -> FlowOut:
    return FlowOut(
        source=flow.source,
        source_id=flow.source_id,
        source_category_id=flow.source_category,
        target=flow.target,
        target_id=flow.target_id,
        target_category_id=flow.target_category,
        amount=f"{flow.amount:.2f}",
        chosen=flow.chosen,
    )


@router.get("/funding")
def month_funding(fin: Fin, month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]) -> FundingOut:
    with finance_errors():
        found = funding.month_funding(fin, calendar_month(month))
    return FundingOut(
        flows=[_flow_out(f) for f in found.flows],
        order=found.order,
        transactions=[transaction_out(t) for t in found.transactions],
        later=f"{found.later:.2f}",
        returned=[
            ReturnedOut(
                income_id=r.income_id,
                expense_id=r.expense_id,
                category_id=r.category_id,
                amount=f"{r.amount:.2f}",
            )
            for r in found.returned
        ],
    )


@router.put("/funding/order", status_code=_NO_CONTENT)
def set_order(body: OrderIn, fin: Fin) -> Response:
    with finance_errors():
        funding.set_order(fin, body.category_ids)
    return Response(status_code=_NO_CONTENT)


@router.get("/entries/{entry_id}/paid-by")
def paid_by(entry_id: uuid.UUID, fin: Fin) -> PaidByOut:
    with finance_errors():
        found = funding.paid_by(fin, entry_id)
    return PaidByOut(
        chosen_id=found.chosen_id,
        flows=[_flow_out(f) for f in found.flows],
        options=[transaction_out(t) for t in found.options],
        groups=_groups_out(found.groups),
        invoice=f"{found.invoice.year:04d}-{found.invoice.month:02d}" if found.invoice else None,
    )


@router.put("/entries/{entry_id}/paid-by", status_code=_NO_CONTENT)
def choose(entry_id: uuid.UUID, body: PaidByIn, fin: Fin) -> Response:
    with finance_errors():
        funding.choose(fin, entry_id, body.income_id)
    return Response(status_code=_NO_CONTENT)


@router.put("/incomes/{income_id}/expenses", status_code=_NO_CONTENT)
def attach(income_id: uuid.UUID, body: ExpensesIn, fin: Fin) -> Response:
    with finance_errors():
        funding.attach(fin, income_id, add=body.add, remove=body.remove)
    return Response(status_code=_NO_CONTENT)


@router.get("/cards/{card_id}/invoice/paid-by")
def invoice_paid_by(card_id: uuid.UUID, fin: Fin, month: Month) -> InvoicePaidByOut:
    with finance_errors():
        found = funding.invoice_paid_by(fin, card_id, calendar_month(month))
    return InvoicePaidByOut(
        chosen_id=found.chosen_id,
        chosen=found.chosen,
        purchases=found.purchases,
        flows=[_flow_out(f) for f in found.flows],
        options=[transaction_out(t) for t in found.options],
        groups=_groups_out(found.groups),
    )


@router.put("/cards/{card_id}/invoice/paid-by", status_code=_NO_CONTENT)
def choose_invoice(card_id: uuid.UUID, body: PaidByIn, fin: Fin, month: Month) -> Response:
    with finance_errors():
        funding.choose_invoice(fin, card_id, calendar_month(month), body.income_id)
    return Response(status_code=_NO_CONTENT)
