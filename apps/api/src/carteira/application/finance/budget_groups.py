"""Grupos do orçamento por % da receita do mês (estilo AUVP): criar, mudar, apagar e o mês.

- A pessoa escolhe o nome, a % e as categorias de gasto do grupo; o app não sugere nada.
- Só categorias de gasto da própria pessoa (de outra = não encontrada; de receita = erro).
  Pôr uma categoria num grupo tira ela do grupo em que estava.
- A receita do mês é a do resumo (entradas menos estornos, sem transferências nem
  categorias neutras), só em reais; o gasto também.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceBudgetGroupRow
from carteira.application.finance.accounts import InvalidFinanceInputError, clean_name
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.summary import category_totals
from carteira.application.limits import AccountLimitError
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.budget_groups import BudgetGroup, GroupReport, group_report
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.money import Currency

MAX_GROUPS = 20
MAX_NAME = 40
MAX_CATEGORIES_PER_GROUP = 200
_CENTS = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class GroupInput:
    name: str
    percent: Decimal
    category_ids: Collection[uuid.UUID]


@dataclass(frozen=True, slots=True)
class MonthGroups:
    month: YearMonth
    report: GroupReport
    members: dict[uuid.UUID, uuid.UUID]  # categoria → grupo


def _valid(fin: Finance, data: GroupInput, skip: uuid.UUID | None) -> str:
    name = clean_name(data.name, MAX_NAME)
    if not Decimal(0) < data.percent <= Decimal(100) or data.percent != data.percent.quantize(
        _CENTS
    ):
        raise InvalidFinanceInputError("Percentual: acima de 0 e até 100, com até 2 casas.")
    if len(set(data.category_ids)) > MAX_CATEGORIES_PER_GROUP:
        raise InvalidFinanceInputError("Categorias demais no grupo.")
    for row in fin.repo.budget_groups(fin.user_id):
        if row.name.casefold() == name.casefold() and row.id != skip:
            raise FinanceConflictError("Já existe um grupo com esse nome.")
    kinds = {row.id: row.kind for row in fin.repo.categories(fin.user_id)}
    for category_id in data.category_ids:
        kind = kinds.get(category_id)
        if kind is None:
            raise FinanceNotFoundError("Categoria não encontrada.")
        if kind != CategoryKind.EXPENSE.value:
            raise InvalidFinanceInputError("Grupo do orçamento é só para categoria de gasto.")
    return name


def create_group(fin: Finance, data: GroupInput) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto nem duplicam
    name = _valid(fin, data, None)
    if fin.repo.count_budget_groups(fin.user_id) >= MAX_GROUPS:
        raise AccountLimitError(f"Limite de {MAX_GROUPS} grupos do orçamento atingido.")
    row = FinanceBudgetGroupRow(user_id=fin.user_id, name=name, percent=data.percent)
    fin.repo.add_budget_group(row)
    fin.repo.set_group_members(fin.user_id, row.id, set(data.category_ids))
    fin.audit.record(fin.user_id, "finance.budget_group_created", "grupo do orçamento")
    return row.id


def update_group(fin: Finance, group_id: uuid.UUID, data: GroupInput) -> None:
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.budget_group(fin.user_id, group_id)
    if row is None:
        raise FinanceNotFoundError("Grupo não encontrado.")
    row.name = _valid(fin, data, group_id)
    row.percent = data.percent
    fin.repo.set_group_members(fin.user_id, group_id, set(data.category_ids))
    fin.audit.record(fin.user_id, "finance.budget_group_changed", "grupo do orçamento")


def delete_group(fin: Finance, group_id: uuid.UUID) -> None:
    """Apaga o grupo; as categorias dele ficam soltas (nada mais muda)."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.budget_group(fin.user_id, group_id)
    if row is None:
        raise FinanceNotFoundError("Grupo não encontrado.")
    fin.repo.delete_budget_group(row)
    fin.audit.record(fin.user_id, "finance.budget_group_deleted", "grupo do orçamento")


def month_groups(fin: Finance, month: YearMonth) -> MonthGroups:
    totals = [t for t in category_totals(fin, month) if t.currency is Currency.BRL]
    income = sum((t.total for t in totals if t.kind is CategoryKind.INCOME), Decimal(0))
    spent = {
        t.category_id: t.total
        for t in totals
        if t.kind is CategoryKind.EXPENSE and t.category_id is not None
    }
    groups = [
        BudgetGroup(row.id, row.name, row.percent) for row in fin.repo.budget_groups(fin.user_id)
    ]
    members = fin.repo.group_members(fin.user_id)
    return MonthGroups(month, group_report(income, groups, members, spent), members)
