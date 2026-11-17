"""Proventos: extrato, visão geral (indicadores, meses, ranking) e cadastro manual.

Sempre do usuário da sessão. Provento de outra pessoa (ou id inválido) = 404.
Excluir provento importado = 409 (sai desfazendo a importação).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, model_validator

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.api.deps import CurrentUserId, Today, audit, income, ledger, require_web_client
from carteira.api.formatting import money_out, pct_out, plain
from carteira.application import income as income_cases
from carteira.application.imports import load_portfolio
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

router = APIRouter(prefix="/income", tags=["proventos"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Income = Annotated[IncomeRepository, Depends(income)]
Audit = Annotated[AuditRepository, Depends(audit)]
_NOT_FOUND = "Provento não encontrado."


class IncomeIn(BaseModel):
    pay_date: date
    ticker: str = Field(min_length=1, max_length=12)
    kind: Literal["dividendo", "jcp", "rendimento", "outro"]
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    currency: Literal["BRL", "USD"] = "BRL"
    ex_date: date | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=28, decimal_places=10)

    @model_validator(mode="after")
    def _ex_date_before_payment(self) -> "IncomeIn":
        if self.ex_date is not None and self.ex_date > self.pay_date:
            raise ValueError("A data com não pode ser depois do pagamento.")
        return self

    def to_event(self) -> IncomeEvent:
        return IncomeEvent(
            pay_date=self.pay_date,
            ticker=self.ticker,
            kind=IncomeKind(self.kind),
            amount=Money(self.amount, Currency(self.currency)),
            ex_date=self.ex_date,
            quantity=self.quantity,
        )


class IncomeEventOut(BaseModel):
    id: uuid.UUID
    pay_date: date
    ex_date: date | None
    ticker: str
    kind: str
    amount: str
    quantity: str | None
    currency: str
    source: Literal["manual", "import"]
    import_file_name: str | None
    created_at: datetime


class IncomeSummaryOut(BaseModel):
    currency: str
    total: str
    last_12_months: str
    monthly_average: str
    this_month: str
    previous_month: str


class MonthIncomeOut(BaseModel):
    month: str
    currency: str
    amount: str


class TickerIncomeOut(BaseModel):
    ticker: str
    currency: str
    last_12_months: str
    total: str
    yield_on_cost: str | None


class IncomeOverviewOut(BaseModel):
    summary: list[IncomeSummaryOut]
    months: list[MonthIncomeOut]
    tickers: list[TickerIncomeOut]
    events: list[IncomeEventOut]


class CreatedOut(BaseModel):
    id: uuid.UUID


def _event_out(view: income_cases.IncomeView) -> IncomeEventOut:
    event = view.event
    return IncomeEventOut(
        id=view.id,
        pay_date=event.pay_date,
        ex_date=event.ex_date,
        ticker=event.ticker,
        kind=event.kind.value,
        amount=money_out(event.amount),
        quantity=plain(event.quantity) if event.quantity is not None else None,
        currency=event.amount.currency,
        source="import" if view.import_id else "manual",
        import_file_name=view.import_file_name,
        created_at=view.created_at,
    )


@router.get("")
def overview(
    user_id: CurrentUserId, repo: Ledger, income_repo: Income, today: Today
) -> IncomeOverviewOut:
    try:
        views = income_cases.list_income(income_repo, repo, user_id)
        state = load_portfolio(repo, user_id).state
        costs = {ticker: position.total_cost for ticker, position in state.positions.items()}
        data = income_cases.income_overview([view.event for view in views], costs, today)
    except (DomainError, ArithmeticError):
        # Dado antigo fora das regras atuais não pode travar a tela inteira com um 500.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar os proventos com os dados salvos.",
        ) from None
    return IncomeOverviewOut(
        summary=[
            IncomeSummaryOut(
                currency=item.currency,
                total=money_out(item.total),
                last_12_months=money_out(item.last_12_months),
                monthly_average=money_out(item.monthly_average),
                this_month=money_out(item.this_month),
                previous_month=money_out(item.previous_month),
            )
            for item in data.summaries.values()
        ],
        months=[
            MonthIncomeOut(month=str(m.month), currency=m.currency, amount=money_out(m.amount))
            for m in data.months
        ],
        tickers=[
            TickerIncomeOut(
                ticker=t.ticker,
                currency=t.currency,
                last_12_months=money_out(t.last_12_months),
                total=money_out(t.total),
                yield_on_cost=pct_out(t.yield_on_cost),
            )
            for t in data.tickers
        ],
        events=[_event_out(view) for view in views],
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_income(
    body: IncomeIn, user_id: CurrentUserId, repo: Ledger, income_repo: Income, audit_repo: Audit
) -> CreatedOut:
    try:
        event = body.to_event()
        return CreatedOut(
            id=income_cases.create_income(income_repo, repo, audit_repo, user_id, event)
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_income(
    event_id: str, user_id: CurrentUserId, repo: Ledger, income_repo: Income, audit_repo: Audit
) -> Response:
    try:
        parsed = uuid.UUID(event_id)
        income_cases.delete_income(income_repo, repo, audit_repo, user_id, parsed)
    except (ValueError, income_cases.IncomeNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except income_cases.ImportedIncomeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
