"""Lançamentos recorrentes de Finanças (AUVP): o modelo que se repete e o que cada mês pede.

- `GET/POST /finance/recurring`, `PUT/DELETE /finance/recurring/{id}`: os modelos (valor com
  sinal: saída negativa; descrição cifrada na pessoa).
- `GET /finance/recurring/due?month=AAAA-MM`: as ocorrências do mês e o estado de cada uma
  (`open`, `posted`, `skipped` ou `arrived`: já está nos lançamentos). A em aberto ou que já
  veio traz `suggested_amount` e `suggested_count`: a média dos últimos lançamentos do modelo,
  para "outro valor". `missing`: três dias depois do previsto, com lançamento posterior na
  conta, ela não apareceu.
- `POST /finance/recurring/{id}/post`: cria o lançamento à mão no dia previsto (só a partir
  dele), com o valor do modelo ou outro, no mesmo sentido; o mesmo mês não lança duas vezes.
- `POST /finance/recurring/{id}/skip` e `DELETE /finance/recurring/{id}/skip?month=`: pular
  o mês e desfazer o "pular".

Nada é lançado sozinho. Modelo, conta ou categoria de outra pessoa = 404. Anti-CSRF no
roteador inteiro; a escrita passa pelo limitador por minuto como as demais.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import Fin, calendar_month
from carteira.application.finance import recurring as cases
from carteira.application.finance.context import FinanceConflictError, FinanceNotFoundError
from carteira.core.crypto import DecryptionError
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])
_MONTH = r"^\d{4}-\d{2}$"


@contextmanager
def _errors() -> Iterator[None]:
    """Erros de domínio viram 404, 409 ou 422 sem dado nenhum além da mensagem."""
    try:
        yield
    except FinanceNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except FinanceConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DecryptionError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "A chave de cifra do servidor (APP_MASTER_KEY) mudou: os dados de Finanças não abrem.",
        ) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valor fora do intervalo aceito."
        ) from None


def _id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Lançamento recorrente não encontrado."
        ) from None


def _optional_month(raw: str | None) -> YearMonth | None:
    return None if raw is None else calendar_month(raw)


class RecurringIn(BaseModel):
    description: str = Field(min_length=1, max_length=cases.MAX_DESCRIPTION)
    account_id: uuid.UUID
    category_id: uuid.UUID | None = None
    # Com sinal: saída negativa, entrada positiva (zero é recusado no caso de uso).
    amount: Decimal = Field(max_digits=15, decimal_places=2)
    day: int = Field(ge=1, le=31)
    every_months: int = Field(ge=1, le=60)
    start: str = Field(pattern=_MONTH)
    end: str | None = Field(default=None, pattern=_MONTH)


class RecurringOut(BaseModel):
    id: uuid.UUID
    description: str
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    amount: str
    day: int
    every_months: int
    start: str
    end: str | None


class OccurrenceOut(BaseModel):
    recurring_id: uuid.UUID
    description: str
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    amount: str
    date: str
    state: cases.OccurrenceState
    # O lançamento criado (`posted`) ou o que já a realizou (`arrived`).
    transaction_id: uuid.UUID | None
    # Em aberto ou que já veio: a média dos últimos lançamentos do modelo (quantos entraram em
    # `suggested_count`), para "outro valor". Sem histórico ou igual ao do modelo: nulo e 0.
    suggested_amount: str | None = None
    suggested_count: int = 0
    # O dia passou, o extrato da conta já foi além dele e ela não apareceu.
    missing: bool = False


class PostIn(BaseModel):
    month: str = Field(pattern=_MONTH)
    # Outro valor (conta de luz); omitido = o do modelo. Mesmo sentido do modelo.
    amount: Decimal | None = Field(default=None, max_digits=15, decimal_places=2)


class PostOut(BaseModel):
    transaction_id: uuid.UUID


class SkipIn(BaseModel):
    month: str = Field(pattern=_MONTH)


def _input(body: RecurringIn) -> cases.RecurringInput:
    return cases.RecurringInput(
        description=body.description,
        account_id=body.account_id,
        category_id=body.category_id,
        amount=body.amount,
        day=body.day,
        every=body.every_months,
        start=calendar_month(body.start),
        end=_optional_month(body.end),
    )


def _out(view: cases.RecurringView) -> RecurringOut:
    return RecurringOut(
        id=view.id,
        description=view.description,
        account_id=view.account_id,
        category_id=view.category_id,
        amount=f"{view.amount:.2f}",
        day=view.day,
        every_months=view.every,
        start=str(view.start),
        end=None if view.end is None else str(view.end),
    )


@router.get("/recurring")
def list_recurring(fin: Fin) -> list[RecurringOut]:
    with _errors():
        return [_out(item) for item in cases.list_recurring(fin)]


@router.post("/recurring", status_code=status.HTTP_201_CREATED)
def create_recurring(body: RecurringIn, fin: Fin) -> RecurringOut:
    with _errors():
        return _out(cases.create_recurring(fin, _input(body)))


@router.get("/recurring/due")
def due(
    fin: Fin, today: Today, month: Annotated[str, Query(pattern=_MONTH)]
) -> list[OccurrenceOut]:
    with _errors():
        return [
            OccurrenceOut(
                recurring_id=item.recurring_id,
                description=item.description,
                account_id=item.account_id,
                category_id=item.category_id,
                amount=f"{item.amount:.2f}",
                date=item.on.isoformat(),
                state=item.state,
                transaction_id=item.transaction_id,
                suggested_amount=(
                    None if item.suggestion is None else f"{item.suggestion.amount:.2f}"
                ),
                suggested_count=0 if item.suggestion is None else item.suggestion.count,
                missing=item.missing,
            )
            for item in cases.with_missing(
                fin, cases.month_occurrences(fin, calendar_month(month)), today
            )
        ]


@router.put("/recurring/{recurring_id}")
def update_recurring(recurring_id: str, body: RecurringIn, fin: Fin) -> RecurringOut:
    with _errors():
        return _out(cases.update_recurring(fin, _id(recurring_id), _input(body)))


@router.delete("/recurring/{recurring_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recurring(recurring_id: str, fin: Fin) -> Response:
    with _errors():
        cases.delete_recurring(fin, _id(recurring_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/recurring/{recurring_id}/post", status_code=status.HTTP_201_CREATED)
def post_occurrence(recurring_id: str, body: PostIn, fin: Fin, today: Today) -> PostOut:
    with _errors():
        created = cases.post_occurrence(
            fin, _id(recurring_id), calendar_month(body.month), today, body.amount
        )
    return PostOut(transaction_id=created)


@router.post("/recurring/{recurring_id}/skip", status_code=status.HTTP_204_NO_CONTENT)
def skip_occurrence(recurring_id: str, body: SkipIn, fin: Fin) -> Response:
    with _errors():
        cases.skip_occurrence(fin, _id(recurring_id), calendar_month(body.month))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/recurring/{recurring_id}/skip", status_code=status.HTTP_204_NO_CONTENT)
def reopen_occurrence(
    recurring_id: str, fin: Fin, month: Annotated[str, Query(pattern=_MONTH)]
) -> Response:
    with _errors():
        cases.reopen_occurrence(fin, _id(recurring_id), calendar_month(month))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
