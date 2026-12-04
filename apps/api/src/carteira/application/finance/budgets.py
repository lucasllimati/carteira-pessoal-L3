"""Orçamento por categoria de gasto (Finanças F3, plano 2026-11-23), em reais.

- Um valor padrão por mês e, se quiser, a exceção de um mês (vale no lugar do padrão).
- Só categoria de gasto da própria pessoa (de outra = não encontrada; de receita = erro).
- O mês: o gasto de cada categoria vem do resumo (saídas menos estornos, sem
  transferências), só em reais; categoria com gasto e sem orçamento aparece à parte.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceBudgetRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.finance.summary import category_totals
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.budget import BudgetLine, budget_for, budget_lines
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.money import Currency

MAX_BUDGETS = 1000
MAX_AMOUNT = Decimal("1000000000000")  # R$ 1 trilhão por categoria e mês


@dataclass(frozen=True, slots=True)
class MonthBudget:
    month: YearMonth
    lines: list[BudgetLine]
    # Categorias com a exceção do mês (as outras usam o padrão).
    overridden: set[uuid.UUID]
    total_budget: Decimal
    total_spent: Decimal


def expense_category_or_raise(fin: Finance, category_id: uuid.UUID) -> None:
    row = fin.repo.category(fin.user_id, category_id)
    if row is None:
        raise FinanceNotFoundError("Categoria não encontrada.")
    if row.kind != CategoryKind.EXPENSE.value:
        raise InvalidFinanceInputError("Orçamento é só para categoria de gasto.")


def set_budget(
    fin: Finance, category_id: uuid.UUID, amount: Decimal, month: YearMonth | None
) -> None:
    """Grava o padrão (`month=None`) ou a exceção do mês, substituindo o que houver."""
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto nem duplicam
    expense_category_or_raise(fin, category_id)
    if not Decimal(0) < amount <= MAX_AMOUNT or amount != amount.quantize(Decimal("0.01")):
        raise InvalidFinanceInputError("Orçamento: valor positivo, até 2 casas.")
    day = None if month is None else month.first_day()
    row = fin.repo.budget(fin.user_id, category_id, day)
    if row is None:
        require_room(fin.repo.count_budgets(fin.user_id), 1, MAX_BUDGETS)
        fin.repo.add_budget(
            FinanceBudgetRow(user_id=fin.user_id, category_id=category_id, month=day, amount=amount)
        )
    else:
        row.amount = amount
    fin.audit.record(
        fin.user_id, "finance.budget_set", "orçamento do mês" if month else "orçamento padrão"
    )


def delete_budget(fin: Finance, category_id: uuid.UUID, month: YearMonth | None) -> None:
    """Apaga o padrão ou a exceção do mês (sem exceção, o mês volta ao padrão)."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.budget(fin.user_id, category_id, None if month is None else month.first_day())
    if row is None:
        raise FinanceNotFoundError("Orçamento não encontrado.")
    fin.repo.delete_budget(row)
    fin.audit.record(
        fin.user_id, "finance.budget_deleted", "orçamento do mês" if month else "orçamento padrão"
    )


def counted_budgets(fin: Finance) -> list[FinanceBudgetRow]:
    """Os orçamentos das categorias que entram nos totais (as neutras ficam de fora)."""
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    return [r for r in fin.repo.budgets(fin.user_id) if r.category_id not in neutral]


def month_budget(fin: Finance, month: YearMonth) -> MonthBudget:
    rows = counted_budgets(fin)
    defaults = {r.category_id: r.amount for r in rows if r.month is None}
    overrides = {
        (r.category_id, YearMonth.from_date(r.month)): r.amount for r in rows if r.month is not None
    }
    categories = {r.category_id for r in rows}
    budgets = {
        c: amount
        for c in categories
        if (amount := budget_for(c, month, defaults, overrides)) is not None
    }
    spent = {
        t.category_id: t.total
        for t in category_totals(fin, month)
        if t.kind is CategoryKind.EXPENSE
        and t.currency is Currency.BRL
        and t.category_id is not None
    }
    lines = budget_lines(spent, budgets)
    return MonthBudget(
        month=month,
        lines=lines,
        overridden={c for c, m in overrides if m == month},
        total_budget=sum(budgets.values(), Decimal(0)),
        total_spent=sum((line.spent for line in lines if line.budget is not None), Decimal(0)),
    )
