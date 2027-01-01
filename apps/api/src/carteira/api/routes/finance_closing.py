"""Conferir o saldo com o banco e fechar o mês, sempre da pessoa da sessão (ADR 0041).

- `GET /finance/closing?month=AAAA-MM`: o saldo de cada conta dia a dia, o que o banco mostra, a
  diferença com as causas prováveis e se o mês pode ser fechado.
- `GET /finance/closing/ahead`: o dinheiro da conta nos próximos dias e o dia em que falta.
- `PUT /finance/closing/accounts/{id}/balance`: quanto o banco mostra.
- `POST /finance/closing/accounts/{id}/adjustment`: cria o ajuste do tamanho da diferença.
- `PUT`/`DELETE /finance/closing/{month}`: fecha e reabre o mês.

Conta de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import (
    CreatedOut,
    Fin,
    TransactionOut,
    finance_errors,
    transaction_out,
)
from carteira.application.finance import closing as cases
from carteira.application.finance.cash import HORIZON, MAX_HORIZON, cash
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.balance_check import CauseKind
from carteira.domain.finance.cash import DueKind

router = APIRouter(
    prefix="/finance/closing", tags=["finanças"], dependencies=[Depends(require_web_client)]
)
_MONTH = r"^20\d{2}-(0[1-9]|1[0-2])$"
Month = Annotated[str, Query(pattern=_MONTH)]
MonthPath = Annotated[str, Path(pattern=_MONTH)]


class MonthIn(BaseModel):
    month: str = Field(pattern=_MONTH)


class BalanceIn(MonthIn):
    balance: Decimal = Field(max_digits=15, decimal_places=2)


class BalanceDayOut(BaseModel):
    day: date
    came_in: str
    went_out: str
    balance: str


class CauseOut(BaseModel):
    kind: CauseKind
    explains: bool
    entries: list[TransactionOut]
    start: date | None
    end: date | None


class AccountClosingOut(BaseModel):
    account_id: uuid.UUID
    name: str
    currency: str
    opening_balance: str
    opening_date: date
    starting: str
    balance: str
    days: list[BalanceDayOut]
    checked_on: date | None
    bank_balance: str | None
    difference: str | None  # app menos banco
    statement_balance: str | None
    causes: list[CauseOut]


class ClosingOut(BaseModel):
    month: str
    as_of: date
    over: bool
    closed: bool
    ready: bool
    pending: int
    accounts: list[AccountClosingOut]
    last_closed: str | None


class DueOut(BaseModel):
    name: str
    amount: str
    kind: DueKind


class CashDayOut(BaseModel):
    day: date
    balance: str
    items: list[DueOut]


class CashAheadOut(BaseModel):
    start: str
    days: list[CashDayOut]
    short_on: date | None
    missing: str
    saved: str
    owed: str


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def _account(item: cases.AccountClosing) -> AccountClosingOut:
    return AccountClosingOut(
        account_id=item.account_id,
        name=item.name,
        currency=item.currency.value,
        opening_balance=f"{item.opening_balance:.2f}",
        opening_date=item.opening_date,
        starting=f"{item.starting:.2f}",
        balance=f"{item.balance:.2f}",
        days=[
            BalanceDayOut(
                day=d.day,
                came_in=f"{d.came_in:.2f}",
                went_out=f"{d.went_out:.2f}",
                balance=f"{d.balance:.2f}",
            )
            for d in item.days
        ],
        checked_on=item.checked_on,
        bank_balance=_money(item.bank_balance),
        difference=_money(item.difference),
        statement_balance=_money(item.statement_balance),
        causes=[
            CauseOut(
                kind=c.kind,
                explains=c.explains,
                entries=[transaction_out(entry) for entry in c.entries],
                start=c.start,
                end=c.end,
            )
            for c in item.causes
        ],
    )


@router.get("")
def closing(fin: Fin, today: Today, month: Month) -> ClosingOut:
    with finance_errors():
        found = cases.closing(fin, YearMonth.parse(month), today)
    return ClosingOut(
        month=str(found.month),
        as_of=found.as_of,
        over=found.over,
        closed=found.closed,
        ready=found.ready,
        pending=found.pending,
        accounts=[_account(item) for item in found.accounts],
        last_closed=str(found.last_closed) if found.last_closed else None,
    )


@router.get("/ahead")
def ahead(
    fin: Fin, today: Today, days: Annotated[int, Query(ge=1, le=MAX_HORIZON)] = HORIZON
) -> CashAheadOut | None:
    with finance_errors():
        found = cash(fin, today, days)
    if found is None:
        return None
    return CashAheadOut(
        start=f"{found.ahead.start:.2f}",
        days=[
            CashDayOut(
                day=d.day,
                balance=f"{d.balance:.2f}",
                items=[DueOut(name=i.name, amount=f"{i.amount:.2f}", kind=i.kind) for i in d.items],
            )
            for d in found.ahead.days
        ],
        short_on=found.ahead.short_on,
        missing=f"{found.ahead.missing:.2f}",
        saved=f"{found.saved:.2f}",
        owed=f"{found.owed:.2f}",
    )


@router.put("/accounts/{account_id}/balance", status_code=status.HTTP_204_NO_CONTENT)
def check_balance(account_id: uuid.UUID, body: BalanceIn, fin: Fin, today: Today) -> Response:
    with finance_errors():
        cases.check_balance(fin, account_id, YearMonth.parse(body.month), body.balance, today)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/accounts/{account_id}/adjustment", status_code=status.HTTP_201_CREATED)
def adjust(account_id: uuid.UUID, body: MonthIn, fin: Fin, today: Today) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=cases.adjust(fin, account_id, YearMonth.parse(body.month), today))


@router.put("/{month}", status_code=status.HTTP_204_NO_CONTENT)
def close_month(month: MonthPath, fin: Fin, today: Today) -> Response:
    with finance_errors():
        cases.close_month(fin, YearMonth.parse(month), today)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{month}", status_code=status.HTTP_204_NO_CONTENT)
def reopen_month(month: MonthPath, fin: Fin) -> Response:
    with finance_errors():
        cases.reopen_month(fin, YearMonth.parse(month))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
