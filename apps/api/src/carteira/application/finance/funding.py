"""De onde saiu o dinheiro: que entrada pagou cada gasto do mês, em reais.

A regra é `domain/finance/funding.py`; aqui ficam a leitura e as duas coisas que a pessoa
muda: a ordem das rendas e a entrada de um gasto. Os valores são os do Resumo (a parte da
pessoa, sem o que devolveram, sem "Para terceiros" e sem crédito de cartão sem categoria).
Nada aqui muda saldo, gasto ou renda.

A compra no cartão sai do dinheiro do mês em que a fatura dela vence, não do mês da compra. O
resgate paga primeiro, e pode ser escolhido como qualquer renda: na mesma conta a escolha é a
ligação da caixinha (`finance_box_uses`); fora dela (compra no cartão), `paid_by_id`.
"""

import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal

from carteira.adapters.persistence.finance import FlowLine
from carteira.adapters.persistence.models import (
    FinanceAccountRow,
    FinanceCategoryRow,
    FinanceTransactionRow,
)
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.box_uses import MAX_USES, BoxBook, guessed
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import billed_on, invoice_of
from carteira.domain.finance.categories import NOT_SAVED, OWED_CATEGORY, CategoryKind
from carteira.domain.finance.funding import (
    Flow,
    Piece,
    SourceGroup,
    SourceKind,
    allocate,
    default_rank,
    income_group,
    net,
)
from carteira.domain.money import Currency

type Groups = dict[SourceGroup, list[uuid.UUID]]

_UNSET = 1000  # quem não tem lugar na ordem da pessoa vem depois de quem tem


@dataclass(frozen=True, slots=True)
class Returned:
    """O que devolveram de um gasto deste mês: já está fora de `flows`, que é só a parte da
    pessoa."""

    income_id: uuid.UUID
    expense_id: uuid.UUID
    category_id: uuid.UUID | None  # a do gasto
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Funding:
    flows: list[Flow]
    order: list[uuid.UUID]  # as categorias de renda, na ordem de gastar
    transactions: list[TransactionView]  # os que aparecem nas ligações
    later: Decimal  # compras deste mês no cartão que só se pagam numa fatura depois dele
    returned: list[Returned]


@dataclass(frozen=True, slots=True)
class PaidBy:
    chosen_id: uuid.UUID | None
    flows: list[Flow]  # só os deste gasto
    options: list[TransactionView]  # as entradas e os resgates que a pessoa pode escolher
    groups: Groups  # os `options` por tipo
    invoice: YearMonth | None  # compra no cartão: o mês em que a fatura vence


@dataclass(frozen=True, slots=True)
class InvoicePaidBy:
    chosen_id: uuid.UUID | None  # a mesma em todas as compras; senão, nulo
    chosen: int  # quantas compras têm escolha
    purchases: int
    flows: list[Flow]  # um total por origem
    options: list[TransactionView]
    groups: Groups


class _Book:
    def __init__(self, fin: Finance) -> None:
        self.fin = fin
        accounts = [a for a in fin.repo.accounts(fin.user_id) if a.currency == Currency.BRL.value]
        self.accounts = {a.id for a in accounts}
        self._cards: dict[uuid.UUID, FinanceAccountRow] = {
            a.id: a for a in accounts if a.kind == AccountKind.CREDIT_CARD.value
        }
        self.cards = set(self._cards)
        self._moved = fin.repo.chosen_invoices(fin.user_id)
        self.categories = {c.id: c for c in fin.repo.categories(fin.user_id)}

    def pay_month(self, row: FlowLine | FinanceTransactionRow) -> YearMonth:
        """Quando o dinheiro sai: no cartão, no vencimento da fatura (a que a pessoa escolheu
        vale); sem as datas, no mês seguinte."""
        account_id, day = row.account_id, row.posted_on
        card = self._cards.get(account_id)
        if card is None:
            return YearMonth.from_date(day)
        if not card.closing_day or not card.due_day:
            return YearMonth.from_date(day).next()
        days = {"closing_day": card.closing_day, "due_day": card.due_day}
        return YearMonth(*invoice_of(billed_on(day, self._moved.get(row.id), **days), **days).month)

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
                if row.name not in NOT_SAVED:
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


def _invoice_hints(
    fin: Finance,
    book: _Book,
    links: Mapping[uuid.UUID, uuid.UUID],
    lines: Sequence[FlowLine],
    month: YearMonth,
) -> dict[uuid.UUID, uuid.UUID]:
    """O resgate que pagou a fatura (uma transferência para o cartão) pagou as compras dela."""
    near = fin.repo.transactions(fin.user_id, start=month.first_day(), end=month.last_day())
    into = {r.transfer_id: r.account_id for r in near if r.transfer_id and r.amount > 0}
    paid = {
        into[r.transfer_id]: links[r.id]
        for r in near
        if r.id in links and r.transfer_id in into and into[r.transfer_id] in book.cards
    }
    return {
        line.id: paid[line.account_id]
        for line in lines
        if line.account_id in paid and book.pay_month(line) == month
    }


def _read(fin: Finance, month: YearMonth) -> tuple[_Book, list[Flow], Decimal]:
    """As ligações do mês e as compras dele no cartão que ficam para depois."""
    book = _Book(fin)
    if not book.accounts:
        return book, [], Decimal(0)
    # A fatura vence até dois meses depois da compra.
    lines = fin.repo.flow_lines(
        fin.user_id,
        book.accounts,
        start=month.shift(-3).first_day(),
        end=month.shift(1).last_day(),
    )
    months = {line.id: book.pay_month(line) for line in lines}
    sides: tuple[list[Piece], list[Piece], list[Piece], list[Piece]] = ([], [], [], [])
    # Mês a mês: o estorno só abate o gasto do próprio mês (no cartão, da própria fatura).
    for each in (month.shift(-1), month, month.shift(1)):
        found = book.split([x for x in lines if months[x.id] == each])
        for side, pieces in zip(sides, found, strict=True):
            side.extend(pieces)
    chosen = {
        expense: income
        for expense, income in fin.repo.paid_by(fin.user_id)
        if expense in months and income in months and _near(months[income], months[expense])
    }
    uses = {u.expense_id: u.withdrawal_id for u in fin.repo.box_uses(fin.user_id)}
    chosen |= uses
    guesses = guessed(fin, month)
    hinted = _invoice_hints(fin, book, guesses | uses, lines, month) | guesses
    here = {key for key, when in months.items() if when == month}
    incomes, taken, expenses, stored = sides
    flows = allocate(here, incomes, taken, expenses, stored=stored, chosen=chosen, hinted=hinted)
    postponed = [
        x for x in lines if YearMonth.from_date(x.posted_on) == month and months[x.id] > month
    ]
    later = sum((p.amount for p in book.split(postponed)[2]), Decimal(0))
    return book, flows, later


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
    book, flows, later = _read(fin, month)
    returned = _returned(fin, book, month)
    ids = {key for f in flows for key in (f.source_id, f.target_id) if key is not None}
    ids |= {key for r in returned for key in (r.income_id, r.expense_id)}
    return Funding(flows, book.order(), _views(fin, ids), later, returned)


def _returned(fin: Finance, book: _Book, month: YearMonth) -> list[Returned]:
    """As devoluções ligadas aos gastos pagos neste mês (no cartão, os da fatura)."""
    links = fin.repo.reimbursements(fin.user_id)
    if not links:
        return []
    neutral = {key for key, row in book.categories.items() if row.is_neutral}
    paid = {
        row.id: row.category_id
        for row in fin.repo.transactions(
            fin.user_id, start=month.shift(-3).first_day(), end=month.last_day()
        )
        if row.account_id in book.accounts
        and row.category_id not in neutral
        and book.pay_month(row) == month
    }
    return [
        Returned(link.income_id, link.expense_id, paid[link.expense_id], link.amount)
        for link in links
        if link.expense_id in paid
    ]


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
    """Um gasto ou o que foi guardado: os dois saem de uma renda."""
    row = fin.repo.transaction(fin.user_id, expense_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    category = book.categories.get(row.category_id) if row.category_id else None
    if (
        row.amount >= 0
        or row.transfer_id is not None
        or row.account_id not in book.accounts
        or (category is not None and category.name in NOT_SAVED)
    ):
        raise FinanceConflictError("Só uma saída em reais tem de onde saiu o dinheiro.")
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


def _can_pay(book: _Book, boxes: BoxBook, row: FinanceTransactionRow) -> bool:
    return _is_income(book, row) or boxes.is_withdrawal(row)


def _source(
    fin: Finance, book: _Book, boxes: BoxBook, source_id: uuid.UUID
) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, source_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if not _can_pay(book, boxes, row):
        raise FinanceConflictError("Escolha uma renda ou um resgate em reais.")
    return row


def paid_by(fin: Finance, expense_id: uuid.UUID) -> PaidBy:
    book, boxes = _Book(fin), BoxBook(fin)
    row = _expense(fin, book, expense_id)
    month = book.pay_month(row)
    _, flows, _ = _read(fin, month)
    uses = {u.expense_id: u.withdrawal_id for u in fin.repo.box_uses(fin.user_id)}
    chosen = uses.get(row.id, row.paid_by_id)
    options, withdrawals = _options(fin, book, boxes, month)
    if chosen is not None and chosen not in options:
        options.add(chosen)
        if row.id in uses:
            withdrawals.append(chosen)
    views = _views(fin, options)
    return PaidBy(
        chosen,
        [f for f in flows if f.target_id == row.id],
        views,
        _groups(book, views, withdrawals),
        month if row.account_id in book.cards else None,
    )


def _options(
    fin: Finance, book: _Book, boxes: BoxBook, month: YearMonth
) -> tuple[set[uuid.UUID], list[uuid.UUID]]:
    """O que pode pagar um gasto do mês (as entradas dele e do anterior) e o que é resgate."""
    linked = fin.repo.linked_amounts(fin.user_id)
    options: set[uuid.UUID] = set()
    withdrawals: list[uuid.UUID] = []
    for r in fin.repo.transactions(
        fin.user_id,
        start=month.shift(-1).first_day(),
        end=month.last_day(),
        account_ids=book.accounts - book.cards,
    ):
        if boxes.is_withdrawal(r):
            withdrawals.append(r.id)
            options.add(r.id)
        # O Pix que só devolveu gastos já foi usado: não paga outro.
        elif _is_income(book, r) and r.amount + linked.get(r.id, 0) > 0:
            options.add(r.id)
    return options, withdrawals


def _groups(
    book: _Book, options: Sequence[TransactionView], withdrawals: Collection[uuid.UUID]
) -> Groups:
    found: Groups = {group: [] for group in SourceGroup}
    for item in options:
        row = book.categories.get(item.category_id) if item.category_id else None
        taken = item.id in withdrawals
        group = SourceGroup.TAKEN if taken else income_group(row.name if row else None)
        found[group].append(item.id)
    return {group: ids for group, ids in found.items() if ids}


def _purchases(
    fin: Finance, book: _Book, card_id: uuid.UUID, month: YearMonth
) -> list[FinanceTransactionRow]:
    """As compras da fatura do cartão que vence em `month`."""
    if card_id not in book.cards:
        raise FinanceNotFoundError("Cartão em reais não encontrado.")
    names = {key: row.name for key, row in book.categories.items()}
    return [
        row
        for row in fin.repo.transactions(
            fin.user_id,
            account_id=card_id,
            start=month.shift(-3).first_day(),
            end=month.last_day(),
        )
        if row.amount < 0
        and row.transfer_id is None
        and (row.category_id is None or names.get(row.category_id) not in NOT_SAVED)
        and book.pay_month(row) == month
    ]


def invoice_paid_by(fin: Finance, card_id: uuid.UUID, month: YearMonth) -> InvoicePaidBy:
    book, boxes = _Book(fin), BoxBook(fin)
    rows = _purchases(fin, book, card_id, month)
    ids = {row.id for row in rows}
    picks = [row.paid_by_id for row in rows]
    same = picks[0] if len(set(picks)) == 1 else None
    options, withdrawals = _options(fin, book, boxes, month)
    if same is not None:
        options.add(same)
    # Um total por origem: a fatura é uma conta só.
    totals: dict[tuple[SourceKind, uuid.UUID | None], Flow] = {}
    for flow in _read(fin, month)[1]:
        if flow.target_id in ids:
            key = (flow.source, flow.source_id)
            before = totals.get(key)
            totals[key] = replace(flow, amount=flow.amount + (before.amount if before else 0))
    options |= {f.source_id for f in totals.values() if f.source_id is not None}
    views = _views(fin, options)
    return InvoicePaidBy(
        same,
        sum(1 for pick in picks if pick is not None),
        len(rows),
        list(totals.values()),
        views,
        _groups(book, views, withdrawals),
    )


def choose_invoice(
    fin: Finance, card_id: uuid.UUID, month: YearMonth, income_id: uuid.UUID | None
) -> None:
    """Uma renda ou um resgate para todas as compras da fatura; nulo volta ao automático."""
    fin.repo.lock_user(fin.user_id)
    book, boxes = _Book(fin), BoxBook(fin)
    rows = _purchases(fin, book, card_id, month)
    source = _source(fin, book, boxes, income_id) if income_id is not None else None
    if source is not None and not _near(YearMonth.from_date(source.posted_on), month):
        raise FinanceConflictError(
            "Escolha uma entrada do mês em que a fatura vence ou do anterior."
        )
    _relink(fin, boxes, source, add=rows if source else [], drop=[] if source else rows)
    fin.audit.record(fin.user_id, "finance.paid_by", "o que paga a fatura")


def _relink(
    fin: Finance,
    boxes: BoxBook,
    source: FinanceTransactionRow | None,
    *,
    add: Collection[FinanceTransactionRow],
    drop: Collection[FinanceTransactionRow],
) -> None:
    """Um gasto tem uma origem só: a escolha nova desfaz a de antes, seja qual for a tabela."""
    uses: dict[uuid.UUID, set[uuid.UUID]] = {}
    for use in fin.repo.box_uses(fin.user_id):
        uses.setdefault(use.withdrawal_id, set()).add(use.expense_id)
    moved = {row.id for row in (*add, *drop)}
    touched = {key for key, expenses in uses.items() if expenses & moved}
    for key in touched:
        uses[key] -= moved
    for row in (*add, *drop):
        row.paid_by_id = None
    if source is not None:
        mine = uses.setdefault(source.id, set())
        box = boxes.is_withdrawal(source)
        for row in add:
            same = row.account_id == source.account_id and boxes.is_spend(row)
            if box and same and len(mine) < MAX_USES:
                mine.add(row.id)
                touched.add(source.id)
            else:
                row.paid_by_id = source.id
    # A origem nova por último: a compra só entra nela depois de sair da outra.
    last = source.id if source is not None else None
    for key in sorted(touched, key=lambda k: k == last):
        fin.repo.set_box_uses(fin.user_id, key, uses[key])


def choose(fin: Finance, expense_id: uuid.UUID, income_id: uuid.UUID | None) -> None:
    """`income_id`: uma renda ou um resgate; nulo volta para o automático."""
    fin.repo.lock_user(fin.user_id)
    book, boxes = _Book(fin), BoxBook(fin)
    row = _expense(fin, book, expense_id)
    source = _source(fin, book, boxes, income_id) if income_id is not None else None
    if source is not None and not _near(YearMonth.from_date(source.posted_on), book.pay_month(row)):
        raise FinanceConflictError(
            "Escolha uma entrada do mês em que este gasto é pago ou do mês anterior."
        )
    _relink(fin, boxes, source, add=[row] if source else [], drop=[] if source else [row])
    fin.audit.record(fin.user_id, "finance.paid_by", "de onde saiu o dinheiro")


def attach(
    fin: Finance,
    income_id: uuid.UUID,
    *,
    add: Collection[uuid.UUID],
    remove: Collection[uuid.UUID],
) -> None:
    """Vários gastos de uma renda ou de um resgate de uma vez. Tudo ou nada. `remove` só
    desfaz o que é dele."""
    fin.repo.lock_user(fin.user_id)
    if set(add) & set(remove):
        raise InvalidFinanceInputError("O mesmo gasto está para entrar e para sair.")
    book, boxes = _Book(fin), BoxBook(fin)
    source = _source(fin, book, boxes, income_id)
    wanted = [_expense(fin, book, key) for key in set(add)]
    dropped = [_expense(fin, book, key) for key in set(remove)]
    month = YearMonth.from_date(source.posted_on)
    if any(not _near(month, book.pay_month(r)) for r in wanted):
        raise FinanceConflictError("Uma entrada paga gastos do mês dela e do seguinte.")
    boxed = {u.expense_id for u in fin.repo.box_uses(fin.user_id) if u.withdrawal_id == source.id}
    mine = [r for r in dropped if r.paid_by_id == source.id or r.id in boxed]
    _relink(fin, boxes, source, add=wanted, drop=mine)
    fin.audit.record(fin.user_id, "finance.paid_by", "gastos de uma renda")
