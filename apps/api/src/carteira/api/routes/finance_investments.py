"""Investimentos e o dinheiro no banco, sempre da pessoa da sessão.

- `GET /finance/investment-matches?month=AAAA-MM`: os proventos, os DARFs e os aportes do mês com
  o lançamento que combina.
- `POST /finance/investment-matches/accept`: confirma os pares marcados, todos ou nenhum.

De outra pessoa nunca aparece, e confirmar o que não é par = 409. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    TaxRepository,
)
from carteira.api.deps import DbSession, Today, assets, main_ledger, require_web_client, tax
from carteira.api.routes.finance import (
    Fin,
    Gate,
    TransactionOut,
    calendar_month,
    finance_errors,
    finance_slot,
    transaction_out,
)
from carteira.application.finance import investment_matches as cases

router = APIRouter(
    prefix="/finance/investment-matches",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)
_MONTH = r"^\d{4}-\d{2}$"


def _sources(
    db: DbSession,
    main: Annotated[LedgerRepository, Depends(main_ledger)],
    asset_repo: Annotated[AssetRepository, Depends(assets)],
    tax_repo: Annotated[TaxRepository, Depends(tax)],
) -> cases.Sources:
    return cases.Sources(
        LedgerRepository(db, None),
        IncomeRepository(db, None),
        HoldingRepository(db, None),
        main,
        asset_repo,
        tax_repo,
    )


Sources = Annotated[cases.Sources, Depends(_sources)]


class IncomeMatchOut(BaseModel):
    ticker: str
    pay_date: date
    amount: str
    estimated: bool
    entry: TransactionOut | None


class DarfMatchOut(BaseModel):
    period: str
    amount: str
    due_date: date | None
    paid_on: date | None  # nulo: ainda em aberto no app
    entry: TransactionOut | None


class InvestmentMatchesOut(BaseModel):
    incomes: list[IncomeMatchOut]
    darfs: list[DarfMatchOut]
    invested: str
    sent: str
    sent_entries: list[TransactionOut]
    to_confirm: list[TransactionOut]


class AcceptIn(BaseModel):
    month: str = Field(pattern=_MONTH)
    transaction_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


@router.get("")
def investment_matches(
    fin: Fin,
    gate: Gate,
    today: Today,
    sources: Sources,
    month: Annotated[str, Query(pattern=_MONTH)],
) -> InvestmentMatchesOut:
    period = calendar_month(month)
    with finance_slot(gate, fin.user_id), finance_errors():
        found = cases.investment_matches(fin, sources, period, today)
    return InvestmentMatchesOut(
        incomes=[
            IncomeMatchOut(
                ticker=one.ticker,
                pay_date=one.pay_date,
                amount=f"{one.amount:.2f}",
                estimated=one.estimated,
                entry=transaction_out(one.entry) if one.entry else None,
            )
            for one in found.incomes
        ],
        darfs=[
            DarfMatchOut(
                period=str(one.period),
                amount=f"{one.amount:.2f}",
                due_date=one.due_date,
                paid_on=one.paid_on,
                entry=transaction_out(one.entry) if one.entry else None,
            )
            for one in found.darfs
        ],
        invested=f"{found.invested:.2f}",
        sent=f"{found.sent:.2f}",
        sent_entries=[transaction_out(item) for item in found.sent_entries],
        to_confirm=[transaction_out(item) for item in found.to_confirm],
    )


@router.post("/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept(body: AcceptIn, fin: Fin, gate: Gate, today: Today, sources: Sources) -> Response:
    period = calendar_month(body.month)
    with finance_slot(gate, fin.user_id), finance_errors():
        cases.accept(fin, sources, period, today, body.transaction_ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
