"""Planejar e conferir os gastos em Finanças: cofrinho, inflação pessoal e fora do padrão.

- `GET /finance/piggy-banks`: quanto guardar por mês para cada previsão que não é mensal.
- `PUT /finance/piggy-banks/{forecast_id}`: quanto já está guardado para a próxima vez.
- `GET /finance/personal-inflation`: gasto dos últimos 12 meses contra os 12 anteriores e o
  IPCA; `null` sem gasto em cada um dos 24 meses.
- `GET /finance/unusual?month=AAAA-MM`: os gastos do mês muito acima do comum da categoria.

Previsão de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, get_inflation_provider, require_web_client
from carteira.api.routes.finance import Fin, calendar_month, finance_errors, finance_id
from carteira.application.finance import planning as cases
from carteira.application.finance.unusual import unusual_spending
from carteira.application.fixed_income import InflationProvider

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])


class PiggyBankOut(BaseModel):
    forecast_id: uuid.UUID
    name: str
    category_id: uuid.UUID
    amount: str
    due: str
    # Meses que ainda dá para guardar, contando este (no mínimo 1).
    months_left: int
    saved: str
    missing: str
    per_month: str


class PiggyBanksOut(BaseModel):
    items: list[PiggyBankOut]
    per_month: str
    saved: str


class PiggyBankIn(BaseModel):
    saved: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    due: str = Field(pattern=r"^\d{4}-\d{2}$")


class CategoryInflationOut(BaseModel):
    category_id: uuid.UUID | None
    before: str
    now: str
    pct: str | None  # nulo = sem gasto no ano anterior


class PersonalInflationOut(BaseModel):
    first: str
    last: str
    before: str
    now: str
    pct: str
    ipca_pct: str | None
    categories: list[CategoryInflationOut]


@router.get("/piggy-banks")
def piggy_banks(fin: Fin, today: Today) -> PiggyBanksOut:
    with finance_errors():
        found = cases.piggy_banks(fin, today)
    return PiggyBanksOut(
        items=[
            PiggyBankOut(
                forecast_id=p.forecast.id,
                name=p.forecast.name,
                category_id=p.forecast.category_id,
                amount=f"{p.forecast.amount:.2f}",
                due=str(p.bank.due),
                months_left=p.bank.months_left,
                saved=f"{p.bank.saved:.2f}",
                missing=f"{p.bank.missing:.2f}",
                per_month=f"{p.bank.per_month:.2f}",
            )
            for p in found
        ],
        per_month=f"{sum((p.bank.per_month for p in found), Decimal(0)):.2f}",
        saved=f"{sum((p.bank.saved for p in found), Decimal(0)):.2f}",
    )


@router.put("/piggy-banks/{forecast_id}", status_code=status.HTTP_204_NO_CONTENT)
def save_piggy_bank(forecast_id: str, body: PiggyBankIn, fin: Fin, today: Today) -> Response:
    with finance_errors():
        key = finance_id(forecast_id, "Previsão não encontrada.")
        cases.save_piggy_bank(fin, key, body.saved, calendar_month(body.due), today)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/personal-inflation")
def personal_inflation(
    fin: Fin,
    today: Today,
    ipca: Annotated[InflationProvider | None, Depends(get_inflation_provider)],
) -> PersonalInflationOut | None:
    with finance_errors():
        found = cases.personal_inflation(fin, ipca, today)
    if found is None:
        return None
    return PersonalInflationOut(
        first=str(found.first),
        last=str(found.last),
        before=f"{found.before:.2f}",
        now=f"{found.now:.2f}",
        pct=f"{found.pct:.1f}",
        ipca_pct=None if found.ipca_pct is None else f"{found.ipca_pct:.1f}",
        categories=[
            CategoryInflationOut(
                category_id=c.key,
                before=f"{c.before:.2f}",
                now=f"{c.now:.2f}",
                pct=None if c.pct is None else f"{c.pct:.1f}",
            )
            for c in found.categories
        ],
    )


class UnusualSpendingOut(BaseModel):
    id: uuid.UUID
    posted_on: str
    description: str
    category_id: uuid.UUID
    amount: str  # positivo
    usual: str  # o valor do meio dos gastos anteriores da categoria
    tags: list[str]


@router.get("/unusual")
def unusual(
    fin: Fin, month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]
) -> list[UnusualSpendingOut]:
    with finance_errors():
        found = unusual_spending(fin, calendar_month(month))
    return [
        UnusualSpendingOut(
            id=item.transaction.id,
            posted_on=str(item.transaction.posted_on),
            description=item.transaction.title or item.transaction.description,
            category_id=item.transaction.category_id,
            amount=f"{-item.transaction.amount.amount:.2f}",
            usual=f"{item.usual:.2f}",
            tags=list(item.transaction.tags),
        )
        for item in found
        if item.transaction.category_id is not None
    ]
