"""Orçamento por categoria de gasto (Finanças F3, plano 2026-11-23), em reais.

- Um valor padrão por mês e, se quiser, a exceção de um mês (vale no lugar do padrão).
- Só categoria de gasto da própria pessoa (de outra = não encontrada; de receita = erro).
- O mês: o gasto de cada categoria vem do resumo (saídas menos estornos, sem
  transferências), só em reais; categoria com gasto e sem orçamento aparece à parte.
- Sobra (`carry_from`, só no padrão): o que não foi gasto nos meses fechados desde ali soma
  no mês. Mudar o valor padrão não mexe no passado: os meses fechados ficam com o de antes.
- Remanejar: tira de uma categoria e põe em outra, só no mês, como duas exceções.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceBudgetRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.summary import category_totals, spending_by_month
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.budget import BudgetLine, budget_for, budget_lines, carried_over
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.money import Currency

MAX_BUDGETS = 1000
MAX_CARRY_MONTHS = 60  # até onde a sobra olha para trás
MAX_AMOUNT = Decimal("1000000000000")  # R$ 1 trilhão por categoria e mês


@dataclass(frozen=True, slots=True)
class MonthBudget:
    month: YearMonth
    lines: list[BudgetLine]
    # Categorias com a exceção do mês (as outras usam o padrão).
    overridden: set[uuid.UUID]
    # As que passam a sobra para o mês seguinte.
    carrying: set[uuid.UUID]
    total_budget: Decimal
    total_spent: Decimal


def expense_category_or_raise(fin: Finance, category_id: uuid.UUID) -> None:
    row = fin.repo.category(fin.user_id, category_id)
    if row is None:
        raise FinanceNotFoundError("Categoria não encontrada.")
    if row.kind != CategoryKind.EXPENSE.value:
        raise InvalidFinanceInputError("Orçamento é só para categoria de gasto.")


def set_budget(
    fin: Finance,
    category_id: uuid.UUID,
    amount: Decimal,
    month: YearMonth | None,
    *,
    today: date,
    carry: bool | None = None,
) -> None:
    """Grava o padrão (`month=None`) ou a exceção do mês, substituindo o que houver.
    `carry`: a sobra passa para o mês seguinte, a contar deste (nulo = como estava)."""
    if carry is not None and month is not None:
        raise InvalidFinanceInputError("A sobra passa só no orçamento de todo mês.")
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto nem duplicam
    expense_category_or_raise(fin, category_id)
    if not Decimal(0) < amount <= MAX_AMOUNT or amount != amount.quantize(Decimal("0.01")):
        raise InvalidFinanceInputError("Orçamento: valor positivo, até 2 casas.")
    if month is None:
        _freeze_past(fin, category_id, amount, YearMonth.from_date(today))
    row = _put(fin, category_id, None if month is None else month.first_day(), amount)
    if carry is False:
        row.carry_from = None
    elif carry and row.carry_from is None:
        row.carry_from = YearMonth.from_date(today).first_day()
    fin.audit.record(
        fin.user_id, "finance.budget_set", "orçamento do mês" if month else "orçamento padrão"
    )


def _put(
    fin: Finance, category_id: uuid.UUID, day: date | None, amount: Decimal
) -> FinanceBudgetRow:
    row = fin.repo.budget(fin.user_id, category_id, day)
    if row is not None:
        row.amount = amount
        return row
    require_room(fin.repo.count_budgets(fin.user_id), 1, MAX_BUDGETS)
    row = FinanceBudgetRow(user_id=fin.user_id, category_id=category_id, month=day, amount=amount)
    fin.repo.add_budget(row)
    return row


def _freeze_past(fin: Finance, category_id: uuid.UUID, amount: Decimal, current: YearMonth) -> None:
    """Com a sobra ligada, o valor novo não pode inventar sobra nos meses que já fecharam:
    eles guardam o valor de antes."""
    row = fin.repo.budget(fin.user_id, category_id, None)
    if row is None or row.carry_from is None or row.amount == amount:
        return
    for month in _carry_months(row.carry_from, current):
        if fin.repo.budget(fin.user_id, category_id, month.first_day()) is None:
            _put(fin, category_id, month.first_day(), row.amount)


def _carry_months(start: date, before: YearMonth) -> list[YearMonth]:
    """Os meses fechados cuja sobra ainda conta, em ordem."""
    first = max(YearMonth.from_date(start), before.shift(-MAX_CARRY_MONTHS))
    found = []
    while first < before:
        found.append(first)
        first = first.next()
    return found


def move_budget(
    fin: Finance,
    month: YearMonth,
    source: uuid.UUID,
    target: uuid.UUID,
    amount: Decimal,
    *,
    today: date,
) -> None:
    """Passa `amount` do orçamento de uma categoria para outra, só em `month`: os dois ou
    nenhum. Só sai o que ainda está livre."""
    fin.repo.lock_user(fin.user_id)
    for category_id in (source, target):
        expense_category_or_raise(fin, category_id)
    if source == target:
        raise InvalidFinanceInputError("Escolha duas categorias diferentes.")
    lines = {line.category_id: line for line in month_budget(fin, month, today).lines}
    giver, taker = lines.get(source), lines.get(target)
    if giver is None or giver.budget is None or giver.remaining is None:
        raise FinanceConflictError("A categoria de onde sai não tem orçamento neste mês.")
    # O orçamento do mês nunca chega a zero, e a sobra de outros meses não muda de dono.
    if amount > giver.remaining or amount >= giver.budget:
        raise FinanceConflictError("Não há tanto livre nessa categoria neste mês.")
    before = taker.budget if taker and taker.budget else Decimal(0)
    _put(fin, source, month.first_day(), giver.budget - amount)
    _put(fin, target, month.first_day(), before + amount)
    fin.audit.record(fin.user_id, "finance.budget_moved", "orçamento remanejado no mês")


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


def _carried(
    fin: Finance,
    until: YearMonth,
    rows: list[FinanceBudgetRow],
    planned: Callable[[uuid.UUID, YearMonth], Decimal | None],
) -> dict[uuid.UUID, Decimal]:
    """A sobra de cada categoria até antes de `until`."""
    spans = {
        r.category_id: months
        for r in rows
        if r.carry_from is not None and (months := _carry_months(r.carry_from, until))
    }
    if not spans:
        return {}
    months = max(spans.values(), key=len)
    spent = spending_by_month(fin, months)
    none = [Decimal(0)] * len(months)
    return {
        category: carried_over(
            (planned(category, m), spent.get(category, none)[index])
            for index, m in enumerate(months)
            if m >= span[0]
        )
        for category, span in spans.items()
    }


def month_budget(fin: Finance, month: YearMonth, today: date) -> MonthBudget:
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
    until = min(month, YearMonth.from_date(today))  # só o que já fechou deixa sobra
    carried = _carried(fin, until, rows, lambda c, m: budget_for(c, m, defaults, overrides))
    lines = budget_lines(spent, budgets, carried)
    return MonthBudget(
        month=month,
        lines=lines,
        overridden={c for c, m in overrides if m == month},
        carrying={r.category_id for r in rows if r.carry_from is not None},
        total_budget=sum(budgets.values(), Decimal(0)),
        total_spent=sum((line.spent for line in lines if line.budget is not None), Decimal(0)),
    )
