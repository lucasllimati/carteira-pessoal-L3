"""Resumo do mês em Finanças: saldo das contas, gastos e receitas por categoria.

- Gasto de uma categoria = o que saiu menos o que voltou (estorno) nos lançamentos dela,
  pela data do lançamento. Transferência não conta.
- Sem categoria: o que saiu e o que entrou sem categoria (e fora de transferência).
- Por moeda: real e dólar nunca se somam.
- Tendência: receitas e gastos (pelas mesmas regras) dos `TREND_MONTHS` meses até o
  escolhido, mês sem movimento zerado, para cada moeda das contas da pessoa. Somada no
  banco (`month_flows`): não carrega as linhas nem decifra nada. A janela não passa do
  primeiro mês do calendário (1900-01).
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from carteira.adapters.persistence.finance import MonthFlowSum
from carteira.adapters.persistence.models import FinanceTransactionRow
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

TREND_MONTHS = 6


@dataclass(frozen=True, slots=True)
class CategoryTotal:
    category_id: uuid.UUID | None  # None = sem categoria
    kind: CategoryKind
    currency: Currency
    total: Decimal  # positivo: gasto (saída líquida) ou receita (entrada líquida)
    count: int


@dataclass(frozen=True, slots=True)
class MonthFlow:
    month: YearMonth
    currency: Currency
    income: Decimal
    expense: Decimal  # positivo: o que saiu menos os estornos


@dataclass(frozen=True, slots=True)
class MonthSummary:
    month: YearMonth
    accounts: list[AccountView]
    totals: list[CategoryTotal]
    transfer_suggestions: int
    trend: list[MonthFlow]


def _classified(
    rows: Iterable[FinanceTransactionRow], kinds: dict[uuid.UUID, CategoryKind]
) -> Iterable[tuple[FinanceTransactionRow, CategoryKind, Decimal]]:
    """Cada lançamento fora de transferência, com o tipo e o valor que soma nele."""
    for row in rows:
        if row.transfer_id is not None:
            continue
        kind = _kind(row.category_id, row.amount, kinds)
        yield row, kind, -row.amount if kind is CategoryKind.EXPENSE else row.amount


def _kind(
    category_id: uuid.UUID | None, amount: Decimal, kinds: dict[uuid.UUID, CategoryKind]
) -> CategoryKind:
    """Pela categoria; sem categoria, saída é gasto e entrada é receita."""
    if category_id is not None:
        return kinds.get(category_id, CategoryKind.EXPENSE)
    return CategoryKind.EXPENSE if amount < 0 else CategoryKind.INCOME


def _trend(
    sums: Iterable[MonthFlowSum],
    kinds: dict[uuid.UUID, CategoryKind],
    money: dict[uuid.UUID, Currency],
    months: list[YearMonth],
) -> list[MonthFlow]:
    flows = {
        (month, currency): [Decimal(0), Decimal(0)]
        for currency in sorted(set(money.values()), key=lambda c: c.value)
        for month in months
    }
    for group in sums:
        kind = _kind(group.category_id, group.total, kinds)
        key = (YearMonth(group.year, group.month), money[group.account_id])
        if key in flows:
            if kind is CategoryKind.INCOME:
                flows[key][0] += group.total
            else:
                flows[key][1] -= group.total
    return [
        MonthFlow(month, currency, income, expense)
        for (month, currency), (income, expense) in flows.items()
    ]


def _window(month: YearMonth) -> list[YearMonth]:
    """Os `TREND_MONTHS` meses até `month`, sem passar do primeiro mês do calendário."""
    first = YearMonth(1900, 1)
    index = month.year * 12 + month.month - 1
    available = index - (first.year * 12) + 1
    return [month.shift(offset) for offset in range(1 - min(TREND_MONTHS, available), 1)]


def category_totals(fin: Finance, month: YearMonth) -> list[CategoryTotal]:
    """Só os totais do mês por categoria, tipo e moeda (o orçamento usa só isto)."""
    kinds = {row.id: CategoryKind(row.kind) for row in fin.repo.categories(fin.user_id)}
    return _totals(fin, month, kinds, currencies(fin))


def _totals(
    fin: Finance,
    month: YearMonth,
    kinds: dict[uuid.UUID, CategoryKind],
    money: dict[uuid.UUID, Currency],
) -> list[CategoryTotal]:
    rows = fin.repo.transactions(fin.user_id, start=month.first_day(), end=month.last_day())
    sums: dict[tuple[uuid.UUID | None, CategoryKind, Currency], tuple[Decimal, int]] = {}
    for row, kind, signed in _classified(rows, kinds):
        key = (row.category_id, kind, money[row.account_id])
        total, count = sums.get(key, (Decimal(0), 0))
        sums[key] = (total + signed, count + 1)
    return sorted(
        (
            CategoryTotal(category, kind, currency, total, count)
            for (category, kind, currency), (total, count) in sums.items()
        ),
        key=lambda t: (t.currency.value, t.kind.value, -t.total),
    )


def month_summary(fin: Finance, month: YearMonth) -> MonthSummary:
    # Sem `ensure`: um GET não grava as categorias padrão.
    kinds = {row.id: CategoryKind(row.kind) for row in fin.repo.categories(fin.user_id)}
    money = currencies(fin)
    months = _window(month)
    totals = _totals(fin, month, kinds, money)
    window = timedelta(days=MAX_DAYS)
    pairs = count_transfer_suggestions(
        fin, start=month.first_day() - window, end=month.last_day() + window
    )
    flows = fin.repo.month_flows(fin.user_id, start=months[0].first_day(), end=month.last_day())
    trend = _trend(flows, kinds, money, months)
    return MonthSummary(month, list_accounts(fin), totals, pairs, trend)


def average_flow(
    fin: Finance, before: YearMonth, months: int, currency: Currency
) -> tuple[Decimal, Decimal, int] | None:
    """Receita e gasto médios dos `months` meses fechados antes de `before`, contando só
    os meses com movimento (conta nova não puxa a média para baixo). Somado no banco, sem
    decifrar. None quando nenhum mês teve movimento."""
    kinds = {row.id: CategoryKind(row.kind) for row in fin.repo.categories(fin.user_id)}
    money = currencies(fin)
    window = [before.shift(-offset) for offset in range(months, 0, -1)]
    sums = fin.repo.month_flows(fin.user_id, start=window[0].first_day(), end=window[-1].last_day())
    flows = [
        f
        for f in _trend(sums, kinds, money, window)
        if f.currency is currency and (f.income != 0 or f.expense != 0)
    ]
    if not flows:
        return None
    count = len(flows)
    income = sum((f.income for f in flows), Decimal(0)) / count
    expense = sum((max(f.expense, Decimal(0)) for f in flows), Decimal(0)) / count
    cents = Decimal("0.01")
    return income.quantize(cents), expense.quantize(cents), count
