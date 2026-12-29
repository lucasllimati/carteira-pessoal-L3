"""Lançamentos que contam no lugar errado, sempre da pessoa da sessão.

- `GET /finance/bill-payments?month=` e `PUT /finance/bill-payments/{id}`: pagamento de fatura
  contando como gasto, e a correção (vira transferência para o cartão).
- `PUT /finance/moved/{id}`: o dinheiro só mudou de conta; liga no outro lado ou o cria.
- `GET /finance/box-moves` e `PUT /finance/box-moves/{id}`: o que o extrato mostra de caixinha e
  ainda não entrou em nenhuma, e a escolha de qual é (ADR 0053).

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import HoldingRepository
from carteira.api.deps import DbSession, require_web_client
from carteira.api.routes.finance import (
    CreatedOut,
    Fin,
    TransactionOut,
    calendar_month,
    finance_errors,
    transaction_out,
)
from carteira.application.finance import bill_payments as bills
from carteira.application.finance import box_moves as boxes

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])


class BillPaymentOut(BaseModel):
    transaction: TransactionOut
    card_ids: list[uuid.UUID]
    card_id: uuid.UUID | None


class CardIn(BaseModel):
    card_id: uuid.UUID


@router.get("/bill-payments")
def list_bill_payments(
    fin: Fin, month: str = Query(pattern=r"^\d{4}-\d{2}$")
) -> list[BillPaymentOut]:
    with finance_errors():
        return [
            BillPaymentOut(
                transaction=transaction_out(item.transaction),
                card_ids=item.card_ids,
                card_id=item.card_id,
            )
            for item in bills.bill_payments(fin, calendar_month(month))
        ]


@router.put("/bill-payments/{transaction_id}")
def mark_bill_payment(transaction_id: uuid.UUID, body: CardIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=bills.mark_bill_payment(fin, transaction_id, body.card_id))


class AccountIn(BaseModel):
    account_id: uuid.UUID


@router.put("/moved/{transaction_id}")
def move_to_account(transaction_id: uuid.UUID, body: AccountIn, fin: Fin) -> CreatedOut:
    """O dinheiro foi para outra conta da pessoa, ou veio dela: não é gasto nem renda."""
    with finance_errors():
        return CreatedOut(id=bills.move_to_account(fin, transaction_id, body.account_id))


class BoxNameOut(BaseModel):
    id: uuid.UUID
    name: str


class BoxMoveOut(BaseModel):
    transaction: TransactionOut
    box_ids: list[uuid.UUID]
    box_id: uuid.UUID | None


class BoxMovesOut(BaseModel):
    boxes: list[BoxNameOut]
    moves: list[BoxMoveOut]


class BoxIn(BaseModel):
    box_id: uuid.UUID


@router.get("/box-moves")
def list_box_moves(fin: Fin, db: DbSession) -> BoxMovesOut:
    found = boxes.box_moves(fin, HoldingRepository(db, None))
    return BoxMovesOut(
        boxes=[BoxNameOut(id=box.id, name=box.name) for box in found.boxes],
        moves=[
            BoxMoveOut(
                transaction=transaction_out(item.transaction),
                box_ids=item.box_ids,
                box_id=item.box_id,
            )
            for item in found.moves
        ],
    )


@router.put("/box-moves/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def apply_box_move(transaction_id: uuid.UUID, body: BoxIn, fin: Fin, db: DbSession) -> Response:
    with finance_errors():
        boxes.apply_box_move(
            fin,
            HoldingRepository(db, None),
            lambda portfolio: HoldingRepository(db, portfolio),
            transaction_id,
            body.box_id,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
