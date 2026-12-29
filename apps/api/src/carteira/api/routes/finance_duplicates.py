"""Lançamentos repetidos que já entraram, sempre da pessoa da sessão.

- `GET /finance/duplicates?month=AAAA-MM`: os pares do mês, com o que fica e o que sai.
- `POST /finance/duplicates/drop`: apaga o repetido (lixeira de 30 dias).
- `POST /finance/duplicates/keep`: são diferentes; os dois ficam conferidos.

De outra pessoa = 404; o que não é mais par = 409. Anti-CSRF no roteador inteiro.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel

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
from carteira.application.finance import duplicates as cases

router = APIRouter(
    prefix="/finance/duplicates",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)


class RepeatedOut(BaseModel):
    keep: TransactionOut
    drop: TransactionOut


class PairIn(BaseModel):
    keep_id: uuid.UUID
    drop_id: uuid.UUID


@router.get("")
def list_repeated(
    fin: Fin, gate: Gate, month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]
) -> list[RepeatedOut]:
    period = calendar_month(month)
    with finance_slot(gate, fin.user_id), finance_errors():
        found = cases.find_repeated(fin, period)
    return [
        RepeatedOut(keep=transaction_out(one.keep), drop=transaction_out(one.drop)) for one in found
    ]


@router.post("/drop", status_code=status.HTTP_204_NO_CONTENT)
def drop(body: PairIn, fin: Fin, gate: Gate) -> Response:
    with finance_slot(gate, fin.user_id), finance_errors():
        cases.drop_repeated(fin, body.keep_id, body.drop_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/keep", status_code=status.HTTP_204_NO_CONTENT)
def keep(body: PairIn, fin: Fin, gate: Gate) -> Response:
    with finance_slot(gate, fin.user_id), finance_errors():
        cases.keep_both(fin, body.keep_id, body.drop_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
