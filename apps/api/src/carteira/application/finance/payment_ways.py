"""Por onde saiu o dinheiro do mês, em reais: cartão, Pix, boleto... e o que foi investido.

- **Gastos:** os do Resumo (a parte da pessoa, com os estornos abatidos, no mês da compra), sem
  "Para terceiros". A soma das formas é sempre o gasto do mês.
- **Investido ou guardado:** o que saiu em categorias fora dos totais. Não é gasto e fica à parte;
  o que voltou (resgates) também.
- **Forma:** no cartão, a conta; em dinheiro vivo, a conta; no resto, o texto do banco
  (`domain/finance/payment_way.py`). O pagamento da fatura é transferência e não aparece: as
  compras dela já contaram.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from carteira.application.finance.context import DESCRIPTION, Finance
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import read_installment
from carteira.domain.finance.categories import NOT_SAVED, OWED_CATEGORY, CategoryKind
from carteira.domain.finance.payment_way import PaymentWay, payment_way
from carteira.domain.money import Currency

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class WayTotal:
    way: PaymentWay
    account_id: uuid.UUID
    total: Decimal
    installments: Decimal  # do total, o que o texto diz ser parcela (não "02/10" solto)
    count: int


@dataclass(frozen=True, slots=True)
class SavedTotal:
    account_id: uuid.UUID
    category_id: uuid.UUID
    saved: Decimal
    returned: Decimal


@dataclass(frozen=True, slots=True)
class PaymentWays:
    spent: list[WayTotal]
    saved: list[SavedTotal]


def month_payment_ways(fin: Finance, month: YearMonth) -> PaymentWays:
    accounts = {
        a.id: AccountKind(a.kind)
        for a in fin.repo.accounts(fin.user_id)
        if a.currency == Currency.BRL.value
    }
    if not accounts:
        return PaymentWays([], [])
    categories = {c.id: c for c in fin.repo.categories(fin.user_id)}
    start, end = month.first_day(), month.last_day()
    texts = {
        row.id: fin.open(DESCRIPTION, row.description)
        for row in fin.repo.transactions(fin.user_id, start=start, end=end)
        if row.account_id in accounts
    }
    spent: dict[tuple[PaymentWay, uuid.UUID], Decimal] = defaultdict(Decimal)
    parts: dict[tuple[PaymentWay, uuid.UUID], Decimal] = defaultdict(Decimal)
    ids: dict[tuple[PaymentWay, uuid.UUID], set[uuid.UUID]] = defaultdict(set)
    saved: dict[tuple[uuid.UUID, uuid.UUID], list[Decimal]] = defaultdict(lambda: [_ZERO, _ZERO])
    for line in fin.repo.flow_lines(fin.user_id, set(accounts), start=start, end=end):
        category = categories.get(line.category_id) if line.category_id else None
        if category is not None and category.is_neutral:
            if category.name not in NOT_SAVED:
                saved[line.account_id, category.id][line.value > 0] += abs(line.value)
            continue
        # Sem categoria, só a saída é gasto (a mesma regra do Resumo).
        if category is None and line.value > 0:
            continue
        if category is not None and (
            category.kind == CategoryKind.INCOME.value or category.name == OWED_CATEGORY
        ):
            continue
        kind, text = accounts[line.account_id], texts.get(line.id, "")
        if kind is AccountKind.CREDIT_CARD:
            way = PaymentWay.CARD
        elif kind is AccountKind.CASH:
            way = PaymentWay.CASH
        else:
            way = payment_way(text)
        key = (way, line.account_id)
        spent[key] -= line.value
        ids[key].add(line.id)
        if way is PaymentWay.CARD and line.value < 0:
            found = read_installment(text)
            if found is not None and found.explicit:
                parts[key] -= line.value
    return PaymentWays(
        [WayTotal(*key, total, parts[key], len(ids[key])) for key, total in spent.items()],
        [SavedTotal(*key, out, back) for key, (out, back) in saved.items()],
    )
