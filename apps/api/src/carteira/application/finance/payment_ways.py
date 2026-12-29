"""Por onde saiu o dinheiro do mês, em reais: cartão, Pix, boleto... e o que foi investido.

- **Gastos:** os do Resumo (a parte da pessoa, com os estornos abatidos, no mês da compra), sem
  "Para terceiros". A soma das formas é sempre o gasto do mês.
- **Investido ou guardado:** o que saiu em categorias fora dos totais. Não é gasto e fica à parte;
  o que voltou (resgates) também. As transferências entre uma conta do dia a dia e a da
  corretora entram aqui, no dia em que o dinheiro saiu ou voltou.
- **Forma:** no cartão, a conta; no resto, a que a pessoa disse (`paid_with`); sem isso, em
  dinheiro vivo a conta, e nas outras o texto do banco (`domain/finance/payment_way.py`).
- O pagamento da fatura é transferência e não aparece: as compras dela já contaram.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    DESCRIPTION,
    TITLE,
    Finance,
    FinanceNotFoundError,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import read_installment
from carteira.domain.finance.categories import NOT_SAVED, OWED_CATEGORY, CategoryKind
from carteira.domain.finance.investment_matches import is_broker
from carteira.domain.finance.payment_way import CHOSEN_WAYS, PaymentWay, payment_way
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class WayEntry:
    id: uuid.UUID
    description: str
    title: str | None
    posted_on: date
    amount: Decimal  # a parte da pessoa, com sinal
    chosen: PaymentWay | None


@dataclass(frozen=True, slots=True)
class WayTotal:
    way: PaymentWay
    account_id: uuid.UUID
    total: Decimal
    installments: Decimal  # do total, o que o texto diz ser parcela (não "02/10" solto)
    count: int
    entries: list[WayEntry]  # vazio no cartão: a forma dele vem da conta


@dataclass(frozen=True, slots=True)
class SavedTotal:
    account_id: uuid.UUID
    category_id: uuid.UUID | None  # nulo: transferência para a conta da corretora, `account_id`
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
    rows = {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=start, end=end)
        if row.account_id in accounts
    }
    spent: dict[tuple[PaymentWay, uuid.UUID], Decimal] = defaultdict(Decimal)
    parts: dict[tuple[PaymentWay, uuid.UUID], Decimal] = defaultdict(Decimal)
    # Um lançamento repartido em categorias vem em várias linhas: aqui ele é um só.
    values: dict[tuple[PaymentWay, uuid.UUID], dict[uuid.UUID, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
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
        row, kind = rows[line.id], accounts[line.account_id]
        text = fin.open(DESCRIPTION, row.description)
        if kind is AccountKind.CREDIT_CARD:
            way = PaymentWay.CARD
        elif row.paid_with is not None:
            way = PaymentWay(row.paid_with)
        elif kind is AccountKind.CASH:
            way = PaymentWay.CASH
        else:
            way = payment_way(text)
        key = (way, line.account_id)
        spent[key] -= line.value
        values[key][line.id] += line.value
        if way is PaymentWay.CARD and line.value < 0:
            found = read_installment(text)
            if found is not None and found.explicit:
                parts[key] -= line.value
    return PaymentWays(
        [
            WayTotal(
                *key,
                total,
                parts[key],
                len(values[key]),
                []
                if key[0] is PaymentWay.CARD
                else [_entry(fin, rows[k], value) for k, value in values[key].items()],
            )
            for key, total in spent.items()
        ],
        [
            *(SavedTotal(*key, out, back) for key, (out, back) in saved.items()),
            *_with_brokers(fin, rows.values()),
        ],
    )


def _with_brokers(fin: Finance, rows: Iterable[FinanceTransactionRow]) -> list[SavedTotal]:
    """O que foi para cada corretora e o que voltou. Conta o lado de cá; o de lá é o mesmo
    dinheiro. Entre duas corretoras, nada saiu do investido."""
    accounts = {a.id: a for a in fin.repo.accounts(fin.user_id)}
    brokers = {
        key
        for key, a in accounts.items()
        if a.kind != AccountKind.CREDIT_CARD.value and is_broker(a.institution, normalize(a.name))
    }
    moved = [
        row
        for row in rows
        if row.transfer_id is not None
        and row.account_id not in brokers
        and accounts[row.account_id].kind != AccountKind.CREDIT_CARD.value
    ]
    groups = {row.transfer_id for row in moved if row.transfer_id is not None}
    if not brokers or not groups:
        return []
    # O outro lado pode ter caído noutro mês: busca pela ligação, não pela data.
    broker_of = {
        row.transfer_id: row.account_id
        for row in fin.repo.transactions_where(fin.user_id, transfer_ids=groups)
        if row.account_id in brokers
    }
    totals: dict[uuid.UUID, list[Decimal]] = defaultdict(lambda: [_ZERO, _ZERO])
    for row in moved:
        broker = broker_of.get(row.transfer_id)
        if broker is not None:
            totals[broker][row.amount > 0] += abs(row.amount)
    return [SavedTotal(key, None, out, back) for key, (out, back) in totals.items()]


def _entry(fin: Finance, row: FinanceTransactionRow, value: Decimal) -> WayEntry:
    return WayEntry(
        row.id,
        fin.open(DESCRIPTION, row.description),
        fin.open(TITLE, row.title) if row.title else None,
        row.posted_on,
        value,
        PaymentWay(row.paid_with) if row.paid_with else None,
    )


def put_paid_with(fin: Finance, row: FinanceTransactionRow, way: PaymentWay | None) -> None:
    """Nulo volta ao que o texto do banco conta."""
    if way is None:
        row.paid_with = None
        return
    if way not in CHOSEN_WAYS:
        raise InvalidFinanceInputError("Escolha Pix, transferência, boleto, débito ou dinheiro.")
    account = fin.repo.account(fin.user_id, row.account_id)
    if account is None or account.kind == AccountKind.CREDIT_CARD.value:
        raise InvalidFinanceInputError("No cartão de crédito, a forma é o próprio cartão.")
    row.paid_with = way.value


def choose_way(fin: Finance, ids: Sequence[uuid.UUID], way: PaymentWay | None) -> None:
    """A mesma forma para vários lançamentos. Não muda saldo, renda nem gasto."""
    fin.repo.lock_user(fin.user_id)
    found = fin.repo.transactions_by_ids(fin.user_id, set(ids))
    if len(found) != len(set(ids)):
        raise FinanceNotFoundError("Lançamento não encontrado.")
    for row in found:
        put_paid_with(fin, row, way)
    fin.audit.record(fin.user_id, "finance.paid_with", "forma de pagamento de lançamentos")
