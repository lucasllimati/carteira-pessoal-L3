"""O extrato da conta da corretora e os proventos (ADR 0058), sempre da pessoa da sessão.

- `GET /finance/broker-credits`: os proventos que a corretora creditou no último ano, cada um ao
  lado do que está em Proventos, na carteira em uso, e o que era esperado e não caiu.
- `POST /finance/broker-credits/register`: lança os marcados, todos ou nenhum; o estimado sai.
- `POST /finance/broker-credits/arrange`: categoria e subcategoria do que já estava sem nenhuma.

Crédito que não é da pessoa ou que já mudou = 409. Anti-CSRF no roteador inteiro.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import IncomeRepository, LedgerRepository
from carteira.api.deps import Today, income, ledger, require_web_client
from carteira.api.formatting import plain
from carteira.api.routes.finance import Fin, Gate, finance_errors, finance_slot
from carteira.application.finance import broker_credits as cases

router = APIRouter(
    prefix="/finance/broker-credits",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)


@dataclass(frozen=True, slots=True)
class Portfolio:
    """Os proventos e os lançamentos da carteira em uso."""

    income: IncomeRepository
    ledger: LedgerRepository


def _portfolio(
    incomes: Annotated[IncomeRepository, Depends(income)],
    entries: Annotated[LedgerRepository, Depends(ledger)],
) -> Portfolio:
    return Portfolio(incomes, entries)


Current = Annotated[Portfolio, Depends(_portfolio)]


class BrokerCreditOut(BaseModel):
    transaction_id: uuid.UUID
    account_id: uuid.UUID
    ticker: str
    kind: str  # "outro" num reembolso: não deu para saber se era dividendo ou JCP
    reimbursement: bool
    paid_on: date
    amount: str
    quantity: str | None
    status: cases.CreditStatus
    recorded: str | None  # o valor que está em Proventos


class AbsentOut(BaseModel):
    ticker: str
    kind: str
    reimbursement: bool
    pay_date: date
    amount: str
    estimated: bool


class BrokerCreditsOut(BaseModel):
    credits: list[BrokerCreditOut]
    absent: list[AbsentOut]  # está em Proventos e não caiu, com 5 dias de folga
    since: date | None  # o primeiro provento lido no extrato
    loose: int  # linhas reconhecidas e ainda sem categoria


class RegisterIn(BaseModel):
    transaction_ids: list[uuid.UUID] = Field(min_length=1, max_length=cases.MAX_REGISTER)


class DoneOut(BaseModel):
    done: int


@router.get("")
def broker_credits(fin: Fin, gate: Gate, today: Today, current: Current) -> BrokerCreditsOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = cases.broker_credits(fin, current.income, current.ledger, today)
    return BrokerCreditsOut(
        credits=[
            BrokerCreditOut(
                transaction_id=item.transaction_id,
                account_id=item.account_id,
                ticker=item.event.ticker,
                kind=item.event.kind.value,
                reimbursement=item.event.reimbursement,
                paid_on=item.event.pay_date,
                amount=f"{item.event.amount.amount:.2f}",
                quantity=None if item.event.quantity is None else plain(item.event.quantity),
                status=item.status,
                recorded=None if item.recorded is None else f"{item.recorded:.2f}",
            )
            for item in found.credits
        ],
        absent=[
            AbsentOut(
                ticker=item.event.ticker,
                kind=item.event.kind.value,
                reimbursement=item.event.reimbursement,
                pay_date=item.event.pay_date,
                amount=f"{item.event.amount.amount:.2f}",
                estimated=item.estimated,
            )
            for item in found.absent
        ],
        since=found.since,
        loose=found.loose,
    )


@router.post("/register")
def register(body: RegisterIn, fin: Fin, gate: Gate, today: Today, current: Current) -> DoneOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        return DoneOut(
            done=cases.register(fin, current.income, current.ledger, today, body.transaction_ids)
        )


@router.post("/arrange")
def arrange(fin: Fin, gate: Gate, today: Today) -> DoneOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        return DoneOut(done=cases.arrange_existing(fin, today))
