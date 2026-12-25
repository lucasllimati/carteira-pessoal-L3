"""Dívidas e financiamentos em Finanças (ADR 0034), sempre da pessoa da sessão.

- `GET`/`POST /finance/loans`, `PUT`/`DELETE /finance/loans/{id}`: o contrato e a situação de
  hoje (saldo, juros pagos e a pagar, próxima parcela).
- `GET /finance/loans/{id}/installments`: a tabela inteira.
- `POST /finance/loans/{id}/simulate` (`{extra}`): amortizar hoje. Só calcula.

Dívida de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import Fin, finance_errors, finance_id
from carteira.application.finance import loans as cases
from carteira.domain.finance.loans import MAX_INSTALLMENTS, Method, Outcome, RatePeriod

router = APIRouter(
    prefix="/finance/loans", tags=["finanças"], dependencies=[Depends(require_web_client)]
)
_MISSING = "Dívida não encontrada."
_FIRST_DAY, _LAST_DAY = date(1971, 1, 1), date(2099, 12, 31)


class LoanIn(BaseModel):
    name: str = Field(min_length=1, max_length=cases.MAX_NAME)
    method: Method
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    rate_pct: Decimal = Field(ge=0, le=cases.MAX_RATE_PCT, decimal_places=6)
    rate_period: RatePeriod
    months: int = Field(ge=1, le=MAX_INSTALLMENTS)
    first_due: date = Field(ge=_FIRST_DAY, le=_LAST_DAY)
    # O saldo que o banco mostra e o dia dele: os dois ou nenhum.
    balance: Decimal | None = Field(default=None, gt=0, max_digits=15, decimal_places=2)
    balance_on: date | None = Field(default=None, ge=_FIRST_DAY, le=_LAST_DAY)

    def to_input(self) -> cases.LoanInput:
        return cases.LoanInput(**self.model_dump())


class LoanOut(BaseModel):
    id: uuid.UUID
    name: str
    method: Method
    amount: str
    rate_pct: str
    rate_period: RatePeriod
    months: int
    first_due: date
    balance_informed: str | None
    balance_on: date | None
    # Situação de hoje, com as parcelas vencidas tidas como pagas.
    paid: int
    balance: str
    interest_paid: str
    interest_left: str
    next_payment: str | None
    next_due: date | None
    last_due: date
    yearly_pct: str


class InstallmentOut(BaseModel):
    number: int
    due: date
    payment: str
    interest: str
    principal: str
    balance: str


class SimulateIn(BaseModel):
    extra: Decimal = Field(gt=0, max_digits=15, decimal_places=2)


class OutcomeOut(BaseModel):
    months: int
    payment: str
    interest: str
    interest_saved: str


class SimulationOut(BaseModel):
    shorter: OutcomeOut  # mantém a parcela, acaba antes
    lighter: OutcomeOut  # mantém o prazo, parcela menor


def _out(view: cases.LoanView) -> LoanOut:
    data, state = view.data, view.state
    return LoanOut(
        id=view.id,
        name=data.name,
        method=data.method,
        amount=f"{data.amount:.2f}",
        rate_pct=f"{data.rate_pct.normalize():f}",
        rate_period=data.rate_period,
        months=data.months,
        first_due=data.first_due,
        balance_informed=None if data.balance is None else f"{data.balance:.2f}",
        balance_on=data.balance_on,
        paid=state.paid,
        balance=f"{state.balance:.2f}",
        interest_paid=f"{state.interest_paid:.2f}",
        interest_left=f"{state.interest_left:.2f}",
        next_payment=None if state.next is None else f"{state.next.payment:.2f}",
        next_due=view.next_due,
        last_due=view.last_due,
        yearly_pct=f"{view.yearly_pct:.2f}",
    )


@router.get("")
def list_loans(fin: Fin, today: Today) -> list[LoanOut]:
    with finance_errors():
        return [_out(view) for view in cases.list_loans(fin, today)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_loan(body: LoanIn, fin: Fin, today: Today) -> LoanOut:
    with finance_errors():
        return _out(cases.create_loan(fin, body.to_input(), today))


@router.put("/{loan_id}")
def update_loan(loan_id: str, body: LoanIn, fin: Fin, today: Today) -> LoanOut:
    with finance_errors():
        return _out(cases.update_loan(fin, finance_id(loan_id, _MISSING), body.to_input(), today))


@router.delete("/{loan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_loan(loan_id: str, fin: Fin) -> Response:
    with finance_errors():
        cases.delete_loan(fin, finance_id(loan_id, _MISSING))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{loan_id}/installments")
def installments(loan_id: str, fin: Fin) -> list[InstallmentOut]:
    with finance_errors():
        rows = cases.installments(fin, finance_id(loan_id, _MISSING))
    return [
        InstallmentOut(
            number=r.number,
            due=due,
            payment=f"{r.payment:.2f}",
            interest=f"{r.interest:.2f}",
            principal=f"{r.principal:.2f}",
            balance=f"{r.balance:.2f}",
        )
        for due, r in rows
    ]


@router.post("/{loan_id}/simulate")
def simulate(loan_id: str, body: SimulateIn, fin: Fin, today: Today) -> SimulationOut:
    with finance_errors():
        found = cases.simulate(fin, finance_id(loan_id, _MISSING), body.extra, today)
    return SimulationOut(shorter=_outcome(found.shorter), lighter=_outcome(found.lighter))


def _outcome(found: Outcome) -> OutcomeOut:
    return OutcomeOut(
        months=found.months,
        payment=f"{found.payment:.2f}",
        interest=f"{found.interest:.2f}",
        interest_saved=f"{found.interest_saved:.2f}",
    )
