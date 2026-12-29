"""Por onde saiu o dinheiro do mês, em reais: cartão, Pix, boleto... e o que foi investido.

- **Gastos:** os do Resumo (a parte da pessoa, com os estornos abatidos, no mês da compra), sem
  "Para terceiros". A soma das formas é sempre o gasto do mês.
- **Investido ou guardado:** o que saiu em categorias fora dos totais. Não é gasto e fica à parte;
  o que voltou (resgates) também. As transferências entre uma conta do dia a dia e a da
  corretora entram aqui, no dia em que o dinheiro saiu ou voltou.
- **Forma:** no cartão, a conta; no resto, a que a pessoa disse (`paid_with`); sem isso, em
  dinheiro vivo a conta, e nas outras o texto do banco (`domain/finance/payment_way.py`).
- Quando o texto não diz e a pessoa já disse a forma de outro com o mesmo texto, vale a mesma.
- O pagamento da fatura é transferência e não aparece: as compras dela já contaram.
"""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.brokers import broker_moves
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
from carteira.domain.finance.payment_way import CHOSEN_WAYS, PaymentWay, payment_way
from carteira.domain.finance.rules import strip_numbers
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
    learned: bool  # veio de outro com o mesmo texto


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
    taught, learned = _taught(fin), set[uuid.UUID]()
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
        way, known = _way_of(kind, row, text, taught)
        if known:
            learned.add(line.id)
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
                else [
                    _entry(fin, rows[k], value, learned=k in learned)
                    for k, value in values[key].items()
                ],
            )
            for key, total in spent.items()
        ],
        [
            *(SavedTotal(*key, out, back) for key, (out, back) in saved.items()),
            *_with_brokers(fin, month),
        ],
    )


def _with_brokers(fin: Finance, month: YearMonth) -> list[SavedTotal]:
    totals: dict[uuid.UUID, list[Decimal]] = defaultdict(lambda: [_ZERO, _ZERO])
    for broker, row in broker_moves(fin, month, month):
        totals[broker][row.amount > 0] += abs(row.amount)
    return [SavedTotal(key, None, out, back) for key, (out, back) in totals.items()]


def _key(text: str) -> str:
    return strip_numbers(normalize(text))


def _taught(fin: Finance) -> dict[str, PaymentWay]:
    """O que a pessoa já disse, pelo texto do banco sem os números: vale a última vez."""
    rows = sorted(fin.repo.entries_with_way(fin.user_id), key=lambda r: (r.posted_on, str(r.id)))
    return {
        _key(fin.open(DESCRIPTION, row.description)): PaymentWay(row.paid_with)
        for row in rows
        if row.paid_with is not None
    }


def entry_ways(fin: Finance, start: date, end: date) -> list[tuple[uuid.UUID, PaymentWay]]:
    """A forma de cada lançamento do período, em qualquer moeda, fora transferências."""
    kinds = {a.id: AccountKind(a.kind) for a in fin.repo.accounts(fin.user_id)}
    taught = _taught(fin)
    return [
        (
            row.id,
            _way_of(kinds[row.account_id], row, fin.open(DESCRIPTION, row.description), taught)[0],
        )
        for row in fin.repo.transactions(fin.user_id, start=start, end=end)
        if row.transfer_id is None
    ]


def _way_of(
    kind: AccountKind, row: FinanceTransactionRow, text: str, taught: dict[str, PaymentWay]
) -> tuple[PaymentWay, bool]:
    """(a forma, se veio de outro lançamento com o mesmo texto)."""
    if kind is AccountKind.CREDIT_CARD:
        return PaymentWay.CARD, False
    if row.paid_with is not None:
        return PaymentWay(row.paid_with), False
    if kind is AccountKind.CASH:
        return PaymentWay.CASH, False
    way = payment_way(text)
    if way is PaymentWay.OTHER and _key(text) in taught:
        return taught[_key(text)], True
    return way, False


def _entry(fin: Finance, row: FinanceTransactionRow, value: Decimal, *, learned: bool) -> WayEntry:
    return WayEntry(
        row.id,
        fin.open(DESCRIPTION, row.description),
        fin.open(TITLE, row.title) if row.title else None,
        row.posted_on,
        value,
        PaymentWay(row.paid_with) if row.paid_with else None,
        learned,
    )


def put_paid_with(fin: Finance, row: FinanceTransactionRow, way: PaymentWay | None) -> None:
    """Nulo volta ao que o texto do banco conta."""
    if way is None:
        row.paid_with = None
        return
    if way not in CHOSEN_WAYS:
        raise InvalidFinanceInputError(
            "Escolha Pix, transferência, boleto, débito, dinheiro ou tarifa"
        )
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
