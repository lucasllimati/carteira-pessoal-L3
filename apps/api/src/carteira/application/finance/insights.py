"""Para onde vai o dinheiro do mês, em reais: para que serve cada gasto (natureza), as
subcategorias e o gasto acumulado contra o normal. Só somas do banco: nada é decifrado.

Mesmas regras do resumo: sem transferência, sem categoria fora dos totais e sem "Para
terceiros"; o estorno abate.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.application.finance.context import Finance
from carteira.application.finance.summary import brl_details, brl_expense_days
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.nature import Nature
from carteira.domain.finance.pace import MONTHS, Pace, pace

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class NatureTotal:
    nature: Nature | None  # nulo = a categoria não diz para que serve
    total: Decimal


@dataclass(frozen=True, slots=True)
class SubcategoryTotal:
    category_id: uuid.UUID
    subcategory_id: uuid.UUID
    total: Decimal


@dataclass(frozen=True, slots=True)
class Insights:
    natures: list[NatureTotal]  # do maior para o menor
    subcategories: list[SubcategoryTotal]
    pace: Pace


def month_insights(fin: Finance, month: YearMonth, today: date) -> Insights:
    own = {c.id: c.nature for c in fin.repo.categories(fin.user_id)}
    subs = {s.id: s.nature for s in fin.repo.subcategories(fin.user_id)}
    natures: dict[Nature | None, Decimal] = {}
    details: dict[tuple[uuid.UUID, uuid.UUID], Decimal] = {}
    for category, subcategory, amount in brl_details(fin, month):
        raw = (subs.get(subcategory) if subcategory else None) or (
            own.get(category) if category else None
        )
        nature = Nature(raw) if raw else None
        natures[nature] = natures.get(nature, _ZERO) + amount
        if category and subcategory:
            key = (category, subcategory)
            details[key] = details.get(key, _ZERO) + amount
    before = [month.shift(-offset) for offset in range(MONTHS, 0, -1)]
    closed = [m for m in before if m < YearMonth.from_date(today)]
    return Insights(
        natures=sorted(
            (NatureTotal(n, total) for n, total in natures.items() if total > 0),
            key=lambda item: -item.total,
        ),
        subcategories=sorted(
            (SubcategoryTotal(c, s, total) for (c, s), total in details.items() if total > 0),
            key=lambda item: -item.total,
        ),
        pace=pace(
            brl_expense_days(fin, before[0].first_day(), month.last_day()), month, closed, today
        ),
    )
