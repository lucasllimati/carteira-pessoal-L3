"""Grupos do orçamento por % da receita do mês (estilo AUVP).

- A pessoa cria os grupos (nome e %) e põe as categorias de gasto neles; o app não sugere
  grupos nem percentuais. Uma categoria fica em no máximo um grupo.
- A meta do grupo no mês é a % da receita do mês (o que entrou nas contas, sem
  transferências nem categorias neutras), em centavos com arredondamento bancário. Sem
  receita no mês ainda não há meta: a linha mostra só o gasto.
- O gasto do grupo é a soma do gasto das categorias dele (saídas menos estornos; estorno
  maior que o gasto conta como nada gasto, como no orçamento por categoria). A situação
  segue a mesma regra do orçamento por categoria (`status_of`).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from carteira.domain.finance.budget import BudgetStatus, status_of
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_HUNDRED = Decimal(100)
_CENTS = Decimal("0.01")
_PCT = Decimal("0.1")
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class BudgetGroup:
    id: uuid.UUID
    name: str
    percent: Decimal  # da receita do mês, acima de 0 e até 100


@dataclass(frozen=True, slots=True)
class GroupLine:
    group: BudgetGroup
    target: Decimal | None  # None = sem receita no mês
    spent: Decimal
    remaining: Decimal | None  # negativo = passou da meta
    pct_used: Decimal | None  # uma casa
    status: BudgetStatus


@dataclass(frozen=True, slots=True)
class GroupReport:
    income: Decimal
    lines: list[GroupLine]
    ungrouped: Decimal  # gasto das categorias fora de qualquer grupo
    allocated: Decimal  # soma das % dos grupos (pode passar de 100: a tela avisa)


def group_report(
    income: Decimal,
    groups: Sequence[BudgetGroup],
    members: Mapping[uuid.UUID, uuid.UUID],
    spent: Mapping[uuid.UUID, Decimal],
) -> GroupReport:
    """`members`: categoria → grupo; `spent`: gasto do mês por categoria."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        used: dict[uuid.UUID, Decimal] = {group.id: _ZERO for group in groups}
        ungrouped = _ZERO
        for category_id, amount in spent.items():
            value = max(amount, _ZERO)
            group_id = members.get(category_id)
            if group_id in used:
                used[group_id] += value
            else:
                ungrouped += value
        lines = [_line(group, income, used[group.id]) for group in groups]
        allocated = sum((group.percent for group in groups), _ZERO)
    return GroupReport(income, lines, ungrouped, allocated)


def _line(group: BudgetGroup, income: Decimal, spent: Decimal) -> GroupLine:
    target = (income * group.percent / _HUNDRED).quantize(_CENTS, rounding=ROUND_HALF_EVEN)
    if income <= 0 or target <= 0:
        status = BudgetStatus.NONE if spent > 0 else BudgetStatus.OK
        return GroupLine(group, None, spent, None, None, status)
    pct = (spent / target * _HUNDRED).quantize(_PCT)
    return GroupLine(group, target, spent, target - spent, pct, status_of(spent, target))
