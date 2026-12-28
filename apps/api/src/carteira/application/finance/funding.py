"""De onde saiu o dinheiro: que entrada pagou cada gasto do mês, em reais.

A regra é `domain/finance/funding.py`; aqui ficam a leitura e as duas coisas que a pessoa
muda: a ordem das rendas e a entrada de um gasto. Os valores são os do Resumo (a parte da
pessoa, sem o que devolveram, sem "Para terceiros" e sem crédito de cartão sem categoria).
Nada aqui muda saldo, gasto ou renda.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.finance import FlowLine
from carteira.adapters.persistence.models import FinanceCategoryRow, FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.categories import ADJUSTMENT_CATEGORY, OWED_CATEGORY, CategoryKind
from carteira.domain.finance.funding import Flow, Piece, allocate, default_rank, net
from carteira.domain.money import Currency

_UNSET = 1000  # quem não tem lugar na ordem da pessoa vem depois de quem tem


@dataclass(frozen=True, slots=True)
class Funding:
    flows: list[Flow]
    order: list[uuid.UUID]  # as categorias de renda, na ordem de gastar
    transactions: list[TransactionView]  # os que aparecem nas ligações


@dataclass(frozen=True, slots=True)
class PaidBy:
    chosen_id: uuid.UUID | None
    flows: list[Flow]  # só os deste gasto
    options: list[TransactionView]  # as entradas que a pessoa pode escolher


class _Book:
    def __init__(self, fin: Finance) -> None:
        self.fin = fin
        accounts = [a for a in fin.repo.accounts(fin.user_id) if a.currency == Currency.BRL.value]
        self.accounts = {a.id for a in accounts}
        self.cards = {a.id for a in accounts if a.kind == AccountKind.CREDIT_CARD.value}
        self.categories = {c.id: c for c in fin.repo.categories(fin.user_id)}

    def rank(self, category_id: uuid.UUID | None) -> tuple[int, int, str]:
        row = self.categories.get(category_id) if category_id else None
        placed = row.pay_order if row is not None else None
        name = row.name if row is not None else None
        return (_UNSET if placed is None else placed, default_rank(name), name or "")

    def order(self) -> list[uuid.UUID]:
        incomes = [
            c.id
            for c in self.categories.values()
            if c.kind == CategoryKind.INCOME.value and not c.is_neutral
        ]
        return sorted(incomes, key=self.rank)

    def split(
        self, lines: Sequence[FlowLine]
    ) -> tuple[list[Piece], list[Piece], list[Piece], list[Piece]]:
        """(entradas, voltou da caixinha, gastos, guardado), com o estorno já abatido."""
        incomes: list[Piece] = []
        taken: list[Piece] = []
        expenses: list[Piece] = []
        stored: list[Piece] = []
        for line in lines:
            row = self.categories.get(line.category_id) if line.category_id else None
            into = Piece(line.id, line.category_id, line.posted_on, line.value)
            out = Piece(line.id, line.category_id, line.posted_on, -line.value)
            if row is not None and row.is_neutral:
                if row.name != ADJUSTMENT_CATEGORY:
                    (taken if line.value > 0 else stored).append(into if line.value > 0 else out)
            elif row is None and line.value > 0:
                if line.account_id not in self.cards:
                    incomes.append(into)
            elif row is not None and row.kind == CategoryKind.INCOME.value:
                incomes.append(into)
            elif row is None or row.name != OWED_CATEGORY:
                expenses.append(out)
        ranked = sorted(net(incomes), key=lambda p: (self.rank(p.category_id), p.day, str(p.id)))
        return ranked, net(taken), net(expenses), net(stored)


def _read(fin: Finance, month: YearMonth) -> tuple[_Book, list[Flow]]:
    book = _Book(fin)
    if not book.accounts:
        return book, []
    lines = fin.repo.flow_lines(
        fin.user_id,
        book.accounts,
        start=month.shift(-1).first_day(),
        end=month.shift(1).last_day(),
    )
    sides: tuple[list[Piece], list[Piece], list[Piece], list[Piece]] = ([], [], [], [])
    # Mês a mês: o estorno só abate o gasto do próprio mês, como no Resumo.
    for each in (month.shift(-1), month, month.shift(1)):
        for side, found in zip(
            sides,
            book.split([x for x in lines if YearMonth.from_date(x.posted_on) == each]),
            strict=True,
        ):
            side.extend(found)
    days = {line.id: YearMonth.from_date(line.posted_on) for line in lines}
    chosen = {
        expense: income
        for expense, income in fin.repo.paid_by(fin.user_id)
        if expense in days and income in days and _near(days[income], days[expense])
    }
    chosen |= {u.expense_id: u.withdrawal_id for u in fin.repo.box_uses(fin.user_id)}
    here = {key for key, when in days.items() if when == month}
    incomes, taken, expenses, stored = sides
    return book, allocate(here, incomes, taken, expenses, stored=stored, chosen=chosen)


def _near(income: YearMonth, expense: YearMonth) -> bool:
    """A entrada paga gastos do mês dela e do seguinte."""
    return income in {expense, expense.shift(-1)}


def _views(fin: Finance, ids: set[uuid.UUID]) -> list[TransactionView]:
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    rows = sorted(
        fin.repo.transactions_by_ids(fin.user_id, list(ids)),
        key=lambda r: (r.posted_on, str(r.id)),
        reverse=True,
    )
    return [view(fin, row, money[row.account_id], linked) for row in rows]


def month_funding(fin: Finance, month: YearMonth) -> Funding:
    book, flows = _read(fin, month)
    ids = {key for f in flows for key in (f.source_id, f.target_id) if key is not None}
    return Funding(flows, book.order(), _views(fin, ids))


def set_order(fin: Finance, category_ids: Sequence[uuid.UUID]) -> None:
    """A ordem inteira de uma vez; vazia volta à do app."""
    fin.repo.lock_user(fin.user_id)
    if len(set(category_ids)) != len(category_ids):
        raise InvalidFinanceInputError("A mesma renda aparece duas vezes na ordem.")
    rows: dict[uuid.UUID, FinanceCategoryRow] = {c.id: c for c in fin.repo.categories(fin.user_id)}
    for key in category_ids:
        if key not in rows:
            raise FinanceNotFoundError("Categoria não encontrada.")
        if rows[key].kind != CategoryKind.INCOME.value:
            raise FinanceConflictError("Só categoria de renda entra na ordem.")
    places = {key: place for place, key in enumerate(category_ids)}
    for key, row in rows.items():
        if row.kind == CategoryKind.INCOME.value:
            row.pay_order = places.get(key)
    fin.audit.record(fin.user_id, "finance.pay_order", "ordem das rendas")


def _expense(fin: Finance, book: _Book, expense_id: uuid.UUID) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, expense_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    category = book.categories.get(row.category_id) if row.category_id else None
    if (
        row.amount >= 0
        or row.transfer_id is not None
        or row.account_id not in book.accounts
        or (category is not None and category.is_neutral)
    ):
        raise FinanceConflictError("Só um gasto em reais tem de onde saiu o dinheiro.")
    return row


def _is_income(book: _Book, row: FinanceTransactionRow) -> bool:
    category = book.categories.get(row.category_id) if row.category_id else None
    return (
        row.amount > 0
        and row.transfer_id is None
        and row.account_id in book.accounts - book.cards
        and (
            category is None
            or (category.kind == CategoryKind.INCOME.value and not category.is_neutral)
        )
    )


def _window(day: date) -> tuple[date, date]:
    month = YearMonth.from_date(day)
    return month.shift(-1).first_day(), month.last_day()


def paid_by(fin: Finance, expense_id: uuid.UUID) -> PaidBy:
    book = _Book(fin)
    row = _expense(fin, book, expense_id)
    _, flows = _read(fin, YearMonth.from_date(row.posted_on))
    start, end = _window(row.posted_on)
    linked = fin.repo.linked_amounts(fin.user_id)
    options = {
        r.id
        for r in fin.repo.transactions(
            fin.user_id, start=start, end=end, account_ids=book.accounts - book.cards
        )
        # O Pix que só devolveu gastos já foi usado: não paga outro.
        if _is_income(book, r) and r.amount + linked.get(r.id, 0) > 0
    }
    if row.paid_by_id is not None:
        options.add(row.paid_by_id)
    return PaidBy(row.paid_by_id, [f for f in flows if f.target_id == row.id], _views(fin, options))


def choose(fin: Finance, expense_id: uuid.UUID, income_id: uuid.UUID | None) -> None:
    """`income_id` nulo volta para a ordem."""
    fin.repo.lock_user(fin.user_id)
    book = _Book(fin)
    row = _expense(fin, book, expense_id)
    if income_id is not None:
        income = fin.repo.transaction(fin.user_id, income_id)
        if income is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        start, end = _window(row.posted_on)
        if not _is_income(book, income) or not start <= income.posted_on <= end:
            raise FinanceConflictError(
                "Escolha uma renda em reais do mês do gasto ou do mês anterior."
            )
    row.paid_by_id = income_id
    fin.audit.record(fin.user_id, "finance.paid_by", "de onde saiu o dinheiro")
