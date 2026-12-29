"""Lembretes nos lançamentos, sempre da pessoa da sessão.

- `GET /finance/reminders`: os lançamentos com lembrete, de qualquer mês.
- `PUT`/`DELETE /finance/reminders/{lançamento}`: pôr ou mudar o lembrete, e tirar (resolvido).
- `GET /finance/reminders/people`: os nomes já usados, para sugerir ao ligar pessoas.

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import require_web_client
from carteira.api.routes.finance import Fin, TransactionOut, finance_errors, transaction_out
from carteira.application.finance import entry_reminders as cases

router = APIRouter(
    prefix="/finance/reminders",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)

_NO_CONTENT = status.HTTP_204_NO_CONTENT
Day = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2099, 12, 31))]


class ReminderIn(BaseModel):
    text: str = Field(min_length=1, max_length=cases.MAX_REMINDER)
    on: Day | None = None


@router.get("")
def list_reminders(fin: Fin) -> list[TransactionOut]:
    with finance_errors():
        return [transaction_out(item) for item in cases.reminders(fin)]


@router.get("/people")
def list_known_people(fin: Fin) -> list[str]:
    with finance_errors():
        return cases.known_names(fin)


@router.put("/{transaction_id}", status_code=_NO_CONTENT)
def set_reminder(transaction_id: uuid.UUID, body: ReminderIn, fin: Fin) -> Response:
    with finance_errors():
        cases.set_reminder(fin, transaction_id, body.text, body.on)
    return Response(status_code=_NO_CONTENT)


@router.delete("/{transaction_id}", status_code=_NO_CONTENT)
def clear_reminder(transaction_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        cases.set_reminder(fin, transaction_id, None, None)
    return Response(status_code=_NO_CONTENT)
