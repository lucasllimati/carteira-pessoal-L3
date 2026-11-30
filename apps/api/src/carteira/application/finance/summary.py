"""Resumo do mês em Finanças: saldo das contas, gastos e receitas por categoria.

- Gasto de uma categoria = o que saiu menos o que voltou (estorno) nos lançamentos dela,
  pela data do lançamento. Transferência não conta.
- Sem categoria: o que saiu e o que entrou sem categoria (e fora de transferência).
- Por moeda: real e dólar nunca se somam.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from carteira.application.finance.accounts import AccountView, list_accounts
from carteira.application.finance.context import Finance
from carteira.application.finance.transactions import (
    count_transfer_suggestions,
    currencies,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.transfers import MAX_DAYS
from carteira.domain.money import Currency


@dataclass(frozen=True, slots=True)
class CategoryTotal:
    category_id: uuid.UUID | None  # None = sem categoria
    kind: CategoryKind
    currency: Currency
    total: Decimal  # positivo: gasto (saída líquida) ou receita (entrada líquida)
    count: int


@dataclass(frozen=True, slots=True)
class MonthSummary:
    month: YearMonth
    accounts: list[AccountView]
    totals: list[CategoryTotal]
    transfer_suggestions: int


def month_summary(fin: Finance, month: YearMonth) -> MonthSummary:
    # Sem `ensure`: um GET não grava as categorias padrão.
    kinds = {row.id: CategoryKind(row.kind) for row in fin.repo.categories(fin.user_id)}
    money = currencies(fin)
    sums: dict[tuple[uuid.UUID | None, CategoryKind, Currency], tuple[Decimal, int]] = {}
    for row in fin.repo.transactions(fin.user_id, start=month.first_day(), end=month.last_day()):
        if row.transfer_id is not None:
            continue
        kind = (
            kinds.get(row.category_id, CategoryKind.EXPENSE)
            if row.category_id is not None
            else (CategoryKind.EXPENSE if row.amount < 0 else CategoryKind.INCOME)
        )
        signed = -row.amount if kind is CategoryKind.EXPENSE else row.amount
        key = (row.category_id, kind, money[row.account_id])
        total, count = sums.get(key, (Decimal(0), 0))
        sums[key] = (total + signed, count + 1)
    totals = sorted(
        (
            CategoryTotal(category, kind, currency, total, count)
            for (category, kind, currency), (total, count) in sums.items()
        ),
        key=lambda t: (t.currency.value, t.kind.value, -t.total),
    )
    window = timedelta(days=MAX_DAYS)
    pairs = count_transfer_suggestions(
        fin, start=month.first_day() - window, end=month.last_day() + window
    )
    return MonthSummary(month, list_accounts(fin), totals, pairs)
