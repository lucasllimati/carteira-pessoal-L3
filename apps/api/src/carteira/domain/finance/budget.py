"""Orçamento e gasto (Finanças F3, plano 2026-11-23).

- Orçamento por categoria de gasto: um valor mensal padrão e, se quiser, uma exceção para
  um mês (ex.: dezembro com mais Presentes). A exceção vale no lugar do padrão.
- Gasto da categoria no mês: saídas menos estornos (o mesmo do resumo); estorno maior que
  o gasto conta como nada gasto.
- Situação: `OVER` quando o gasto passa do orçado; `WARN` a partir de 80% (no % com uma
  casa, o da tela); `OK` abaixo disso; `NONE` quando houve gasto sem orçamento.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum

from carteira.domain.calendar import YearMonth
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

WARN_PCT = Decimal(80)
_HUNDRED = Decimal(100)
_PCT = Decimal("0.1")


class BudgetStatus(StrEnum):
    OK = "ok"
    WARN = "warn"
    OVER = "over"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class BudgetLine:
    category_id: uuid.UUID
    budget: Decimal | None
    spent: Decimal
    remaining: Decimal | None  # negativo = passou do orçamento
    pct_used: Decimal | None  # uma casa
    status: BudgetStatus


def budget_for(
    category_id: uuid.UUID,
    month: YearMonth,
    defaults: Mapping[uuid.UUID, Decimal],
    overrides: Mapping[tuple[uuid.UUID, YearMonth], Decimal],
) -> Decimal | None:
    """O orçamento da categoria no mês: a exceção do mês, senão o padrão."""
    return overrides.get((category_id, month), defaults.get(category_id))


def status_of(spent: Decimal, budget: Decimal) -> BudgetStatus:
    """Estourou quando o gasto passa do orçado (no dinheiro exato, junto com o "passou
    R$ X"); aviso a partir de 80% no percentual com uma casa, o mesmo da tela (79,96 de
    100 aparece como 80,0% e já avisa)."""
    if spent > budget:
        return BudgetStatus.OVER
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        pct = (spent / budget * _HUNDRED).quantize(_PCT)
    return BudgetStatus.WARN if pct >= WARN_PCT else BudgetStatus.OK


def budget_lines(
    spent: Mapping[uuid.UUID, Decimal], budgets: Mapping[uuid.UUID, Decimal]
) -> list[BudgetLine]:
    """Uma linha por categoria com orçamento e por categoria com gasto sem orçamento."""
    lines: list[BudgetLine] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for category_id, budget in budgets.items():
            used = max(spent.get(category_id, Decimal(0)), Decimal(0))
            pct = (used / budget * _HUNDRED).quantize(_PCT)
            lines.append(
                BudgetLine(category_id, budget, used, budget - used, pct, status_of(used, budget))
            )
        for category_id, amount in spent.items():
            if category_id in budgets or amount <= 0:
                continue
            lines.append(BudgetLine(category_id, None, amount, None, None, BudgetStatus.NONE))
    return lines
