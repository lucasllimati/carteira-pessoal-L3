"""Criar e editar um lançamento por inteiro: tudo ou nada, num pedido só.

- **Do banco:** data, valor, conta e texto não mudam; o resto (nome, categoria, partes,
  pessoas, ligações) sim. À mão, muda tudo.
- **Partes:** uma compra em várias categorias. O que sobra fica na categoria do lançamento.
- **Pessoas:** cada uma com quanto deve e quando cobrar (`receivables.split_people`).
- **Ligações:** a lista inteira do outro lado (várias entradas para um gasto, ou uma entrada
  para vários gastos), cada uma com quanto conta. O que saiu da lista é desfeito.
- **O outro lado que falta:** a compra que o dinheiro devolveu (ou a entrada que devolveu o gasto)
  é criada já ligada, no mesmo pedido. Se ela estava dentro de um pagamento de fatura, sai dele
  (`purchase_split.py`); se voltou só uma parte, o resto fica a receber da pessoa.
- **O que ele paga:** as dívidas com alguém que o lançamento quita (`payables.set_debts`).
- **Lembrete e pessoas ligadas:** o que rever depois e quem tem a ver (`entry_reminders.py`).
- **Parcelado:** no cartão, entra a parcela digitada e as próximas são projetadas como as da
  fatura. Fora do cartão, vira um recorrente com fim.
- **Vários de uma vez:** categoria, subcategoria, gasto fixo, etiquetas e conferido, todos ou
  nenhum (`update_several`).
- **Campos da tabela:** `set_fields` deixa cada um exatamente com o que veio: a edição na linha e
  o desfazer, que manda o que havia antes.
- **Ligações do período:** a que cada lançamento está ligado, para a tabela (`period_links`).
- **Todo mês ou ano:** o lançamento já conta como o deste mês do recorrente.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import ROUND_DOWN, Decimal
from typing import Literal

from carteira.adapters.persistence.models import FinanceRecurringMonthRow, FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError, category_or_raise
from carteira.application.finance.categorize import rules
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.entry_reminders import put_related, put_reminder
from carteira.application.finance.payables import (
    DebtInput,
    PayableView,
    check_payment,
    paid_by,
    set_debts,
)
from carteira.application.finance.payment_ways import put_paid_with
from carteira.application.finance.purchase_split import separate
from carteira.application.finance.receivables import PersonShare, people_of, split_people
from carteira.application.finance.reconciliation import link_reimbursement, unlink_reimbursement
from carteira.application.finance.recurring import RecurringInput, create_recurring
from carteira.application.finance.subcategories import require_in
from carteira.application.finance.tags import clean_tags, set_marks
from carteira.application.finance.transactions import (
    TransactionInput,
    TransactionView,
    categorize,
    create_transaction,
    currencies,
    set_title,
    update_transaction,
    view,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.cards import MAX_INSTALLMENTS, MIN_INSTALLMENTS
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.payment_way import PaymentWay
from carteira.domain.finance.rules import Rule, pick
from carteira.domain.finance.text import normalize

MAX_PARTS = 10
MAX_LINKS = 30
MAX_MISSING = 5


@dataclass(frozen=True, slots=True)
class Part:
    category_id: uuid.UUID
    subcategory_id: uuid.UUID | None
    amount: Decimal  # sem sinal


@dataclass(frozen=True, slots=True)
class LinkInput:
    other_id: uuid.UUID
    amount: Decimal | None  # nulo = tudo o que couber
    who: str | None = None  # quem pagou; só vale numa ligação nova


@dataclass(frozen=True, slots=True)
class MissingEntry:
    """O outro lado que ainda não está no app."""

    account_id: uuid.UUID
    posted_on: date
    amount: Decimal  # sem sinal: o do outro lado
    description: str
    link: Decimal  # quanto dele é desta ligação
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    note: str | None = None
    who: str | None = None
    rest_on: date | None = None  # o que não voltou fica a receber de `who`, para cobrar neste dia
    payment_id: uuid.UUID | None = None  # o pagamento de fatura em que a compra está


@dataclass(frozen=True, slots=True)
class Details:
    title: str | None
    category_id: uuid.UUID | None
    subcategory_id: uuid.UUID | None
    is_fixed: bool | None
    note: str | None
    tags: Sequence[str]
    reconciled: bool
    parts: Sequence[Part] = ()
    # Nulo = deixa como está.
    people: Sequence[PersonShare] | None = None
    links: Sequence[LinkInput] | None = None
    missing: Sequence[MissingEntry] = ()
    reference_on: date | None = None
    debts: Sequence[DebtInput] | None = None  # as que ele paga; nulo = deixa como está
    # Nulo = deixa como está; texto vazio tira o lembrete.
    reminder: tuple[str, date | None] | None = None
    related: Sequence[str] | None = None
    # Falso = deixa como está; nulo = a do texto do banco.
    paid_with: PaymentWay | Literal[False] | None = False


@dataclass(frozen=True, slots=True)
class Installments:
    """O valor do lançamento é o total da compra; `number` é a parcela que cai na data dele."""

    count: int
    number: int = 1


@dataclass(frozen=True, slots=True)
class Every:
    months: int
    end: YearMonth | None = None


@dataclass(frozen=True, slots=True)
class LinkView:
    id: uuid.UUID
    other: TransactionView
    amount: Decimal


@dataclass(frozen=True, slots=True)
class EntryView:
    transaction: TransactionView
    links: list[LinkView]
    people: list[PersonShare]
    payment: TransactionView | None = None  # o pagamento de fatura de que esta compra saiu
    debts: Sequence[PayableView] = ()  # o que a pessoa devia e este lançamento pagou
    rule: Rule | None = None  # a que vale neste lançamento, escolhida a categoria à mão ou não


def _row(fin: Finance, transaction_id: uuid.UUID) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    return row


def _links_of(
    fin: Finance, row: FinanceTransactionRow
) -> dict[uuid.UUID, tuple[uuid.UUID, Decimal]]:
    """O outro lado → (ligação, quanto)."""
    return {
        (link.income_id if row.amount < 0 else link.expense_id): (link.id, link.amount)
        for link in fin.repo.reimbursements(fin.user_id)
        if row.id in {link.expense_id, link.income_id}
    }


def entry(fin: Finance, transaction_id: uuid.UUID) -> EntryView:
    row = _row(fin, transaction_id)
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    found = _links_of(fin, row)
    others = {o.id: o for o in fin.repo.transactions_by_ids(fin.user_id, list(found))}
    parts = fin.repo.parts(fin.user_id, [row.id])
    payment = next(
        (
            fin.repo.transaction(fin.user_id, line.payment_id)
            for line in fin.repo.split_lines(fin.user_id)
            if line.purchase_id == row.id
        ),
        None,
    )
    return EntryView(
        view(fin, row, money[row.account_id], linked, parts.get(row.id, ())),
        [
            LinkView(link_id, view(fin, others[key], money[others[key].account_id], linked), amount)
            for key, (link_id, amount) in found.items()
            if key in others
        ],
        people_of(fin, row.id),
        view(fin, payment, money[payment.account_id], linked) if payment else None,
        paid_by(fin, row.id),
        None
        if row.transfer_id is not None
        else pick(
            rules(fin),
            normalize(fin.open(DESCRIPTION, row.description)),
            row.account_id,
            row.amount,
        ),
    )


def _check_parts(fin: Finance, row: FinanceTransactionRow, data: Details) -> None:
    if not data.parts:
        return
    if data.category_id is None:
        raise InvalidFinanceInputError("Escolha a categoria do que sobra da compra.")
    if len(data.parts) > MAX_PARTS:
        raise InvalidFinanceInputError(f"Até {MAX_PARTS} partes por lançamento.")
    if any(p.amount <= 0 or p.amount != round(p.amount, 2) for p in data.parts):
        raise InvalidFinanceInputError("Cada parte precisa de um valor, até 2 casas.")
    if sum(p.amount for p in data.parts) >= abs(row.amount):
        raise InvalidFinanceInputError("As partes precisam somar menos que o lançamento.")
    kind = category_or_raise(fin, data.category_id).kind
    for part in data.parts:
        category = category_or_raise(fin, part.category_id)
        if category.kind != kind or category.is_neutral:
            raise InvalidFinanceInputError(
                "As partes precisam ser do mesmo tipo da categoria do lançamento."
            )
        if part.subcategory_id is not None:
            require_in(fin, part.category_id, part.subcategory_id)


def _save_details(fin: Finance, row: FinanceTransactionRow, data: Details) -> None:
    if row.transfer_id is not None and (data.category_id or data.parts):
        raise FinanceConflictError("Transferência não tem categoria: desfaça-a antes.")
    _check_parts(fin, row, data)
    set_title(fin, row.id, data.title)
    set_marks(fin, row.id, data.tags, reconciled=data.reconciled)
    kept = row.category_source in {"rule", "auto"} and row.category_id == data.category_id
    categorize(fin, row.id, data.category_id, note=data.note, keep_note=False, keep_rule=kept)
    if data.subcategory_id is not None:
        require_in(fin, row.category_id, data.subcategory_id)
    fin.repo.update_transaction(
        fin.user_id,
        row.id,
        {
            "subcategory_id": data.subcategory_id,
            "is_fixed": data.is_fixed,
            "reference_on": data.reference_on,
        },
    )
    fin.repo.set_parts(
        fin.user_id, row.id, [(p.category_id, p.subcategory_id, p.amount) for p in data.parts]
    )
    if data.reminder is not None:
        put_reminder(fin, row, *data.reminder)
    if data.related is not None:
        put_related(fin, row, data.related)
    if data.paid_with is not False:
        put_paid_with(fin, row, data.paid_with)
    if data.links is not None:
        _save_links(fin, row, data.links)
    _create_missing(fin, row, data.missing)
    if data.people is not None:
        split_people(fin, row.id, data.people)
    if data.debts is not None:
        set_debts(fin, row, data.debts)
    check_payment(fin, row)


def _save_links(fin: Finance, row: FinanceTransactionRow, wanted: Sequence[LinkInput]) -> None:
    if len(wanted) > MAX_LINKS:
        raise InvalidFinanceInputError(f"Até {MAX_LINKS} ligações por lançamento.")
    if len({w.other_id for w in wanted}) != len(wanted):
        raise InvalidFinanceInputError("O mesmo lançamento aparece duas vezes nas ligações.")
    current = _links_of(fin, row)
    keep = {
        w.other_id
        for w in wanted
        if w.other_id in current and w.amount in {None, current[w.other_id][1]}
    }
    split = {line.id for line in fin.repo.split_lines(fin.user_id)}
    if any(w.other_id in split and w.other_id not in keep for w in wanted):
        raise FinanceConflictError("O valor da compra separada da fatura não muda por aqui.")
    for other, (link_id, _) in current.items():
        if other not in keep:
            unlink_reimbursement(fin, link_id)
    for link in wanted:
        if link.other_id not in keep:
            pair = (row.id, link.other_id) if row.amount < 0 else (link.other_id, row.id)
            link_reimbursement(fin, *pair, link.amount, link.who)


def _create_missing(
    fin: Finance, row: FinanceTransactionRow, missing: Sequence[MissingEntry]
) -> None:
    if len(missing) > MAX_MISSING:
        raise InvalidFinanceInputError(f"Até {MAX_MISSING} lançamentos novos de uma vez.")
    income = row.amount > 0
    for item in missing:
        if item.amount <= 0 or not 0 < item.link <= item.amount:
            raise InvalidFinanceInputError("Confira o valor do lançamento novo e o da ligação.")
        if not income and (item.payment_id is not None or item.rest_on is not None):
            raise InvalidFinanceInputError("Só uma compra sai de uma fatura ou fica a receber.")
        rest = item.amount - item.link
        people = []
        if item.rest_on is not None and rest > 0:
            if not item.who:
                raise InvalidFinanceInputError("Diga quem ainda deve o resto.")
            people = [PersonShare(item.who, rest, item.rest_on)]
        base = TransactionInput(
            item.account_id,
            item.posted_on,
            -item.amount if income else item.amount,
            item.description,
        )
        details = Details(
            title=None,
            category_id=item.category_id,
            subcategory_id=item.subcategory_id,
            is_fixed=None,
            note=item.note,
            tags=(),
            reconciled=False,
            people=people or None,
            links=[LinkInput(row.id, item.link, item.who)],
        )
        created = create_entry(fin, base, details, None)
        if item.payment_id is not None:
            separate(fin, _row(fin, created), item.payment_id)


def update_entry(
    fin: Finance, transaction_id: uuid.UUID, data: Details, base: TransactionInput | None
) -> None:
    """`base` só vale para o lançamento à mão."""
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, transaction_id)
    if base is not None:
        # Valor novo com partes ou pessoas novas: as velhas saem antes de conferir as novas.
        fin.repo.set_parts(fin.user_id, row.id, [])
        if data.people is not None and base.amount != row.amount:
            split_people(fin, row.id, ())
        update_transaction(fin, row.id, replace(base, note=data.note, category_id=None))
    _save_details(fin, row, data)


@dataclass(frozen=True, slots=True)
class Changes:
    """O que muda em vários de uma vez; nulo = fica como está."""

    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    is_fixed: bool | None = None
    reconciled: bool | None = None
    add_tags: Sequence[str] = ()
    # Falso = fica como está; nulo = a do texto do banco.
    paid_with: PaymentWay | Literal[False] | None = False


def update_several(fin: Finance, ids: Collection[uuid.UUID], changes: Changes) -> None:
    """Todos ou nenhum. As etiquetas somam-se às de cada um."""
    if changes == Changes():
        raise InvalidFinanceInputError("Escolha o que mudar.")
    if changes.subcategory_id is not None and changes.category_id is None:
        raise InvalidFinanceInputError("Escolha a categoria da subcategoria.")
    fin.repo.lock_user(fin.user_id)
    rows = list(fin.repo.transactions_by_ids(fin.user_id, set(ids)))
    if len(rows) != len(set(ids)):
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if changes.category_id is not None:
        _check_category(fin, rows, changes.category_id)
        if changes.subcategory_id is not None:
            require_in(fin, changes.category_id, changes.subcategory_id)
        fin.repo.set_category(fin.user_id, [row.id for row in rows], changes.category_id, "manual")
    for row in rows:
        row.tags = clean_tags([*row.tags, *changes.add_tags])
        if changes.subcategory_id is not None:
            row.subcategory_id = changes.subcategory_id
        if changes.is_fixed is not None:
            row.is_fixed = changes.is_fixed
        if changes.reconciled is not None:
            row.reconciled = changes.reconciled
        if changes.paid_with is not False:
            put_paid_with(fin, row, changes.paid_with)
    fin.audit.record(fin.user_id, "finance.entries_changed", f"{len(rows)} lançamentos")


@dataclass(frozen=True, slots=True)
class Fields:
    """O que a tabela muda num lançamento, sempre todos os campos."""

    id: uuid.UUID
    category_id: uuid.UUID | None
    category_source: str | None
    subcategory_id: uuid.UUID | None
    is_fixed: bool | None
    reconciled: bool
    tags: Sequence[str]
    title: str | None
    paid_with: PaymentWay | Literal[False] | None = False  # falso = deixa como está


def set_fields(fin: Finance, items: Sequence[Fields]) -> None:
    """Todos ou nenhum. Não mexe em valor, data, ligação nem em quem deve."""
    fin.repo.lock_user(fin.user_id)
    rows = {row.id: row for row in fin.repo.transactions_by_ids(fin.user_id, {i.id for i in items})}
    if len(rows) != len(items):
        raise FinanceNotFoundError("Lançamento não encontrado.")
    for category_id in {i.category_id for i in items if i.category_id is not None}:
        category_or_raise(fin, category_id)
    for item in items:
        row = rows[item.id]
        if item.category_id is not None and row.transfer_id is not None:
            raise FinanceConflictError("Transferência não tem categoria: desfaça-a antes.")
        if item.subcategory_id is not None:
            require_in(fin, item.category_id, item.subcategory_id)
        if item.category_id is None:
            fin.repo.set_parts(fin.user_id, row.id, [])  # sem a do que sobra, não há partes
        source = (item.category_source or "manual") if item.category_id else None
        fin.repo.set_category(fin.user_id, [row.id], item.category_id, source)
        set_title(fin, row.id, item.title)
        row.subcategory_id = item.subcategory_id
        row.is_fixed = item.is_fixed
        row.reconciled = item.reconciled
        row.tags = clean_tags(item.tags)
        if item.paid_with is not False and item.paid_with != row.paid_with:
            put_paid_with(fin, row, item.paid_with)
    fin.audit.record(fin.user_id, "finance.entries_changed", f"{len(rows)} lançamentos")


@dataclass(frozen=True, slots=True)
class PeriodLink:
    transaction_id: uuid.UUID
    kind: Literal["transfer", "refund"]
    other: TransactionView
    amount: Decimal  # quanto da ligação, sem sinal


def period_links(fin: Finance, start: date, end: date) -> list[PeriodLink]:
    """O outro lado de cada lançamento do período, que pode ser de outro mês: a outra conta da
    transferência ou o gasto e a entrada da devolução. Só decifra o que aparece."""
    rows = {row.id: row for row in fin.repo.transactions(fin.user_id, start=start, end=end)}
    groups = {row.transfer_id for row in rows.values() if row.transfer_id is not None}
    pairs = [
        (mine, other, link.amount)
        for link in fin.repo.reimbursements(fin.user_id)
        for mine, other in (
            (link.expense_id, link.income_id),
            (link.income_id, link.expense_id),
        )
        if mine in rows
    ]
    linked = fin.repo.transactions_by_ids(fin.user_id, {other for _, other, _ in pairs})
    others = {row.id: row for row in linked}
    moved = fin.repo.transactions_where(fin.user_id, transfer_ids=groups) if groups else []
    money = currencies(fin)

    def shown(row: FinanceTransactionRow) -> TransactionView:
        return view(fin, row, money[row.account_id])

    found = [
        PeriodLink(mine, "refund", shown(others[other]), amount)
        for mine, other, amount in pairs
        if other in others
    ]
    sides: dict[uuid.UUID | None, list[FinanceTransactionRow]] = {}
    for row in moved:
        sides.setdefault(row.transfer_id, []).append(row)
    found += [
        PeriodLink(row.id, "transfer", shown(other), abs(other.amount))
        for row in rows.values()
        for other in sides.get(row.transfer_id, [])
        if other.id != row.id
    ]
    return found


def _check_category(
    fin: Finance, rows: Sequence[FinanceTransactionRow], category_id: uuid.UUID
) -> None:
    """Gasto em categoria de gasto e entrada em categoria de receita. No cartão, a entrada é
    estorno e também fica em categoria de gasto."""
    kind = category_or_raise(fin, category_id).kind
    cards = {
        a.id for a in fin.repo.accounts(fin.user_id) if a.kind == AccountKind.CREDIT_CARD.value
    }
    if any(row.transfer_id is not None for row in rows):
        raise FinanceConflictError("Transferência não tem categoria: tire-a da seleção.")
    for row in rows:
        spent = row.amount < 0 or row.account_id in cards
        if kind != (CategoryKind.EXPENSE if spent else CategoryKind.INCOME):
            raise FinanceConflictError(
                "A categoria não serve para todos: escolha só saídas ou só entradas."
            )


def _per_installment(total: Decimal, count: int) -> tuple[Decimal, Decimal]:
    """(a 1ª, as outras): os centavos que sobram vão na 1ª, como nos bancos."""
    each = (total / count).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    return total - each * (count - 1), each


def create_entry(
    fin: Finance, base: TransactionInput, data: Details, repeat: Installments | Every | None
) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)
    account = fin.repo.account(fin.user_id, base.account_id)
    if account is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    description, model = base.description, base
    if isinstance(repeat, Installments):
        if not MIN_INSTALLMENTS <= repeat.count <= MAX_INSTALLMENTS:
            raise InvalidFinanceInputError(f"Parcelas: de {MIN_INSTALLMENTS} a {MAX_INSTALLMENTS}.")
        if not 1 <= repeat.number <= repeat.count:
            raise InvalidFinanceInputError("A parcela não pode passar do total delas.")
        first, each = _per_installment(base.amount, repeat.count)
        if each == 0:
            raise InvalidFinanceInputError("O valor é pequeno demais para tantas parcelas.")
        model = replace(base, amount=each)
        base = replace(base, amount=first if repeat.number == 1 else each)
        if account.kind == AccountKind.CREDIT_CARD:
            suffix = f" parcela {repeat.number}/{repeat.count}"
            base = replace(base, description=description + suffix)
            # O nome aparece sem o "parcela 1/10", que a tela já mostra à parte.
            data = data if data.title else replace(data, title=description)
    created = create_transaction(fin, replace(base, note=None, category_id=data.category_id))
    _save_details(fin, _row(fin, created), data)
    if isinstance(repeat, Every):
        _repeat(fin, created, model, data, repeat)
    elif repeat and account.kind != AccountKind.CREDIT_CARD and repeat.number < repeat.count:
        end = YearMonth.from_date(base.posted_on).shift(repeat.count - repeat.number)
        _repeat(fin, created, model, data, Every(1, end))
    return created


def _repeat(
    fin: Finance, transaction_id: uuid.UUID, base: TransactionInput, data: Details, every: Every
) -> None:
    """O recorrente, com o mês do lançamento já lançado: não aparece de novo como previsto."""
    month = YearMonth.from_date(base.posted_on)
    made = create_recurring(
        fin,
        RecurringInput(
            description=data.title or base.description,
            account_id=base.account_id,
            category_id=_row(fin, transaction_id).category_id,
            amount=base.amount,
            day=base.posted_on.day,
            every=every.months,
            start=month,
            end=every.end,
        ),
    )
    fin.repo.add_recurring_month(
        FinanceRecurringMonthRow(
            user_id=fin.user_id,
            recurring_id=made.id,
            month=month.first_day(),
            status="posted",
            transaction_id=transaction_id,
        )
    )
