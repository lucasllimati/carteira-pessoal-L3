"""Os gráficos de Finanças, sempre da pessoa da sessão e em reais.

- `GET /finance/insights?month=AAAA-MM`: para que serve cada gasto, as subcategorias e o
  gasto acumulado do mês contra o normal.
- `GET /finance/payment-ways?month=AAAA-MM`: por onde saiu o dinheiro (cartão, Pix, boleto) e o
  que foi investido.
- `GET /finance/entry-ways?month=`: a forma de cada lançamento do mês (ou do ano).
- `PUT /finance/payment-ways`: a pessoa diz a forma de um ou mais lançamentos.
- `GET /finance/cards/{id}/upcoming?month=AAAA-MM`: o que já está comprometido nas próximas
  faturas do cartão (alheio = 404).
- `POST /finance/budgets/move`: passa orçamento de uma categoria para outra, só naquele mês.

Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import (
    Fin,
    Gate,
    calendar_month,
    finance_errors,
    finance_id,
    finance_slot,
)
from carteira.application.finance.budgets import move_budget
from carteira.application.finance.cards import upcoming_invoices
from carteira.application.finance.insights import month_insights
from carteira.application.finance.payment_ways import choose_way, entry_ways, month_payment_ways
from carteira.domain.finance.payment_way import PaymentWay

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])

_MONTH = r"^\d{4}-\d{2}$"
type Month = Annotated[str, Query(pattern=_MONTH)]


class NatureOut(BaseModel):
    nature: Literal["essential", "lifestyle", "growth", "giving", "fees", "owed"] | None
    total: str


class SubcategoryTotalOut(BaseModel):
    category_id: uuid.UUID
    subcategory_id: uuid.UUID
    total: str


class PaceDayOut(BaseModel):
    day: date
    spent: str | None
    normal: str | None


class PaceOut(BaseModel):
    months: int
    days: list[PaceDayOut]


class InsightsOut(BaseModel):
    natures: list[NatureOut]
    subcategories: list[SubcategoryTotalOut]
    pace: PaceOut


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


@router.get("/insights")
def insights(fin: Fin, today: Today, month: Month) -> InsightsOut:
    with finance_errors():
        found = month_insights(fin, calendar_month(month), today)
    return InsightsOut(
        natures=[
            NatureOut(nature=n.nature.value if n.nature else None, total=f"{n.total:.2f}")
            for n in found.natures
        ],
        subcategories=[
            SubcategoryTotalOut(
                category_id=s.category_id, subcategory_id=s.subcategory_id, total=f"{s.total:.2f}"
            )
            for s in found.subcategories
        ],
        pace=PaceOut(
            months=found.pace.months,
            days=[
                PaceDayOut(day=d.day, spent=_money(d.spent), normal=_money(d.normal))
                for d in found.pace.days
            ],
        ),
    )


class WayEntryOut(BaseModel):
    id: uuid.UUID
    description: str
    title: str | None
    posted_on: date
    amount: str
    chosen: PaymentWay | None
    learned: bool  # veio de outro com o mesmo texto


class PaidWithIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    way: PaymentWay | None  # nulo = a do texto do banco


class WayOut(BaseModel):
    way: PaymentWay
    account_id: uuid.UUID
    total: str
    installments: str
    count: int
    entries: list[WayEntryOut]


class SavedOut(BaseModel):
    account_id: uuid.UUID
    category_id: uuid.UUID | None  # nulo: foi para a corretora `account_id`
    saved: str
    returned: str


class PaymentWaysOut(BaseModel):
    spent: list[WayOut]
    saved: list[SavedOut]


@router.get("/payment-ways")
def payment_ways(fin: Fin, gate: Gate, month: Month) -> PaymentWaysOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = month_payment_ways(fin, calendar_month(month))
    return PaymentWaysOut(
        spent=[
            WayOut(
                way=w.way,
                account_id=w.account_id,
                total=f"{w.total:.2f}",
                installments=f"{w.installments:.2f}",
                count=w.count,
                entries=[
                    WayEntryOut(
                        id=e.id,
                        description=e.description,
                        title=e.title,
                        posted_on=e.posted_on,
                        amount=f"{e.amount:.2f}",
                        chosen=e.chosen,
                        learned=e.learned,
                    )
                    for e in w.entries
                ],
            )
            for w in found.spent
        ],
        saved=[
            SavedOut(
                account_id=s.account_id,
                category_id=s.category_id,
                saved=f"{s.saved:.2f}",
                returned=f"{s.returned:.2f}",
            )
            for s in found.saved
        ],
    )


class EntryWayOut(BaseModel):
    transaction_id: uuid.UUID
    way: PaymentWay


@router.get("/entry-ways")
def list_entry_ways(
    *, fin: Fin, gate: Gate, month: Month, whole_year: bool = False
) -> list[EntryWayOut]:
    period = calendar_month(month)
    start, end = period.first_day(), period.last_day()
    if whole_year:
        start, end = date(period.year, 1, 1), date(period.year, 12, 31)
    with finance_slot(gate, fin.user_id), finance_errors():
        return [
            EntryWayOut(transaction_id=key, way=way) for key, way in entry_ways(fin, start, end)
        ]


@router.put("/payment-ways", status_code=status.HTTP_204_NO_CONTENT)
def set_payment_way(body: PaidWithIn, fin: Fin) -> Response:
    with finance_errors():
        choose_way(fin, body.ids, body.way)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class UpcomingOut(BaseModel):
    month: str
    due: date
    purchases: str
    installments: str
    total: str


@router.get("/cards/{card_id}/upcoming")
def upcoming(card_id: str, fin: Fin, gate: Gate, month: Month) -> list[UpcomingOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = upcoming_invoices(
            fin, finance_id(card_id, "Cartão não encontrado."), calendar_month(month)
        )
    return [
        UpcomingOut(
            month=str(item.month),
            due=item.due,
            purchases=f"{item.purchases:.2f}",
            installments=f"{item.installments:.2f}",
            total=f"{item.purchases + item.installments:.2f}",
        )
        for item in found
    ]


class MoveIn(BaseModel):
    month: str = Field(pattern=_MONTH)
    from_category_id: uuid.UUID
    to_category_id: uuid.UUID
    amount: Decimal = Field(gt=0, max_digits=15, decimal_places=2)


@router.post("/budgets/move", status_code=status.HTTP_204_NO_CONTENT)
def move(body: MoveIn, fin: Fin, today: Today) -> Response:
    with finance_errors():
        move_budget(
            fin,
            calendar_month(body.month),
            body.from_category_id,
            body.to_category_id,
            body.amount,
            today=today,
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
