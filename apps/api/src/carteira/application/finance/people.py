"""Extrato de cada pessoa com quem se divide: o que gastou, o que pagou e o que falta.

Tudo é derivado do que já existe: os gastos divididos e avulsos (`receivables`), as devoluções
ligadas (`finance_reimbursements`, com quem pagou), o que pagou avulsos e o que ficou de crédito
(`finance_income_credits`). Para cada pessoa, gastou menos pagou = falta, sempre.

Devolução antiga, sem nome gravado: é de quem tinha o gasto inteiro, se era uma pessoa só. Com
várias, ou numa devolução da loja no cartão, não dá para saber e ela fica de fora (dos dois lados).
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from carteira.adapters.persistence.models import FinanceReimbursementRow
from carteira.application.finance.context import Finance
from carteira.application.finance.receivables import NOTE, WHO, list_receivables
from carteira.application.finance.reconciliation import PAID_BY
from carteira.application.finance.settlement import CREDIT_WHO, open_credits
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PersonLine:
    on: date
    kind: Literal["spent", "paid"]
    amount: Decimal
    entry: TransactionView | None  # nulo: avulso sem lançamento
    note: str | None = None


@dataclass(slots=True)
class PersonStatement:
    who: str
    credit: Decimal = _ZERO  # adiantou e ainda não foi usado
    lines: list[PersonLine] = field(default_factory=list)

    def total(self, kind: Literal["spent", "paid"]) -> Decimal:
        return sum((line.amount for line in self.lines if line.kind == kind), _ZERO)


@dataclass(frozen=True, slots=True)
class People:
    people: list[PersonStatement]
    other_currency: int  # gastos em outra moeda, fora das somas


def _sole_owner(fin: Finance) -> dict[uuid.UUID, str]:
    """Gasto → de quem era o que faltava, quando era tudo de uma pessoa só."""
    rows = defaultdict(list)
    for row in fin.repo.receivables(fin.user_id):
        if row.expense_id is not None and row.given_up_on is None:
            rows[row.expense_id].append(row)
    return {
        key: fin.open(WHO, found[0].who)
        for key, found in rows.items()
        if len(found) == 1 and found[0].share is None
    }


class _Book:
    """Junta as linhas por pessoa. O nome vale sem acento nem maiúscula."""

    def __init__(self) -> None:
        self.people: dict[str, PersonStatement] = {}
        # (pessoa, gasto): quanto dele é dela, o que já pagou mais o que falta.
        self.parts: dict[tuple[str, uuid.UUID], Decimal] = defaultdict(lambda: _ZERO)
        self.foreign: set[uuid.UUID] = set()

    def person(self, who: str) -> PersonStatement:
        return self.people.setdefault(normalize(who) or who, PersonStatement(who))

    def part(self, who: str, expense_id: uuid.UUID, amount: Decimal) -> None:
        self.parts[self.person(who).who, expense_id] += amount


def people(fin: Finance, today: date) -> People:
    book = _Book()
    links = fin.repo.reimbursements(fin.user_id)
    ids = {link.income_id for link in links} | {link.expense_id for link in links}
    ids |= {credit.income_id for credit in fin.repo.income_credits(fin.user_id)}
    entries = _views(fin, ids, currencies(fin))
    _payments(fin, book, links, entries)
    _loans(fin, book, entries)
    _open(fin, book, entries, today)
    for (who, expense_id), amount in book.parts.items():
        expense = entries[expense_id]
        book.person(who).lines.append(PersonLine(expense.posted_on, "spent", amount, expense))
    for credit in open_credits(fin):
        book.person(credit.who).credit += credit.amount
    found = list(book.people.values())
    for one in found:
        one.lines.sort(key=lambda line: (line.on, line.kind == "paid"), reverse=True)
    found.sort(key=lambda p: (p.total("paid") - p.total("spent"), p.who))
    return People(found, len(book.foreign))


def _payments(
    fin: Finance,
    book: _Book,
    links: Sequence[FinanceReimbursementRow],
    entries: Mapping[uuid.UUID, TransactionView],
) -> None:
    kind = AccountKind.CREDIT_CARD.value
    cards = {a.id for a in fin.repo.accounts(fin.user_id) if a.kind == kind}
    owners = _sole_owner(fin)
    for link in links:
        income = entries[link.income_id]
        who = fin.open(PAID_BY, link.who) if link.who else None
        if who is None and income.account_id not in cards:
            who = owners.get(link.expense_id)
        if who is None:
            continue
        if income.amount.currency is not Currency.BRL:
            book.foreign.add(link.expense_id)
            continue
        line = PersonLine(income.posted_on, "paid", link.amount, income)
        book.person(who).lines.append(line)
        book.part(who, link.expense_id, link.amount)


def _open(
    fin: Finance, book: _Book, entries: dict[uuid.UUID, TransactionView], today: date
) -> None:
    for item in list_receivables(fin, today).open:
        if item.who is None:
            continue
        if item.expense is None:
            line = PersonLine(item.since, "spent", item.amount, None, item.note)
            book.person(item.who).lines.append(line)
        elif item.currency is not Currency.BRL:
            book.foreign.add(item.expense.id)
        else:
            entries[item.expense.id] = item.expense
            book.part(item.who, item.expense.id, item.amount)


def _views(
    fin: Finance, ids: set[uuid.UUID], money: Mapping[uuid.UUID, Currency]
) -> dict[uuid.UUID, TransactionView]:
    return {
        row.id: view(fin, row, money[row.account_id])
        for row in fin.repo.transactions_by_ids(fin.user_id, ids)
    }


def _loans(
    fin: Finance,
    book: _Book,
    entries: dict[uuid.UUID, TransactionView],
) -> None:
    """Os avulsos já pagos. O que veio num acerto está nos créditos usados; o resto, no próprio
    lembrete recebido."""
    rows = {row.id: row for row in fin.repo.receivables(fin.user_id) if row.expense_id is None}
    covered = set()
    for credit in fin.repo.income_credits(fin.user_id):
        if not credit.is_spent:
            continue
        row = rows.get(credit.receivable_id) if credit.receivable_id else None
        income = entries[credit.income_id]
        covered.add((credit.receivable_id, credit.income_id))
        note = fin.open(NOTE, row.note) if row and row.note else None
        since = row.lent_on if row and row.lent_on else income.posted_on
        lines = book.person(fin.open(CREDIT_WHO, credit.who)).lines
        lines.append(PersonLine(income.posted_on, "paid", credit.amount, income, note))
        lines.append(PersonLine(since, "spent", credit.amount, None, note))
    money = currencies(fin)
    done = [
        row
        for row in rows.values()
        if row.settled_on is not None and (row.id, row.income_id) not in covered
    ]
    incomes = _views(fin, {row.income_id for row in done if row.income_id}, money)
    for row in done:
        settled, amount = row.settled_on, row.amount or _ZERO
        if settled is None:
            continue
        note = fin.open(NOTE, row.note) if row.note else None
        entry = incomes.get(row.income_id) if row.income_id else None
        lines = book.person(fin.open(WHO, row.who)).lines
        lines.append(PersonLine(settled, "paid", amount, entry, note))
        lines.append(PersonLine(row.lent_on or settled, "spent", amount, None, note))
