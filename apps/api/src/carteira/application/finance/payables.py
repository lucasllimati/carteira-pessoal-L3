"""A pagar: o que a pessoa deve a alguém que comprou por ela.

- **O gasto é o pagamento:** a compra não é lançada; quem conta no mês é o Pix que devolve o
  dinheiro, com a categoria dele. O dia da compra vira a data de referência, se ela está vazia.
- **Um pagamento, várias compras:** a soma não passa do valor dele.
- **Pagou uma parte:** a parte paga fica com o pagamento e o resto continua a pagar.
- **Sem lançamento:** pago em dinheiro ou fora do app só sai da lista.

Anotar e pagar não mudam saldo, renda nem gasto. Quem e o motivo ficam cifrados.
"""

import re
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from carteira.adapters.persistence.models import FinancePayableRow, FinanceTransactionRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.application.limits import require_room
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

WHO = "finance_payables.who"
NOTE = "finance_payables.note"
MAX_PAYABLES = 3000
MAX_WHO = 60
MAX_NOTE = 120
MAX_DEBTS = 20
type Method = Literal["pix", "cash", "card", "transfer", "other"]
_ENTRIES = 30
_RECENT = 10


@dataclass(frozen=True, slots=True)
class PayableInput:
    who: str
    note: str | None
    amount: Decimal
    bought_on: date | None
    remind_on: date | None = None
    method: Method | None = None  # como vai pagar; só informa


@dataclass(frozen=True, slots=True)
class DebtInput:
    """Uma dívida que o lançamento paga: uma já anotada (`id`) ou uma nova, já paga."""

    amount: Decimal
    id: uuid.UUID | None = None
    who: str | None = None
    note: str | None = None
    bought_on: date | None = None


@dataclass(frozen=True, slots=True)
class PayableView:
    id: uuid.UUID
    who: str
    note: str | None
    amount: Decimal
    bought_on: date | None
    remind_on: date | None
    paid_on: date | None
    payment: TransactionView | None
    method: str | None = None


@dataclass(frozen=True, slots=True)
class Payables:
    open: list[PayableView]
    paid: list[PayableView]  # os últimos


def _text(raw: str | None, limit: int, label: str) -> str:
    text = " ".join((raw or "").split())
    if len(text) > limit:
        raise InvalidFinanceInputError(f"{label}: até {limit} caracteres.")
    return text


def _view(
    fin: Finance, row: FinancePayableRow, payment: TransactionView | None = None
) -> PayableView:
    return PayableView(
        id=row.id,
        who=fin.open(WHO, row.who),
        note=fin.open(NOTE, row.note) if row.note else None,
        amount=row.amount,
        bought_on=row.bought_on,
        remind_on=row.remind_on,
        paid_on=row.paid_on,
        payment=payment,
        method=row.method,
    )


def list_payables(fin: Finance) -> Payables:
    rows = fin.repo.payables(fin.user_id)
    waiting = [row for row in rows if row.paid_on is None]
    waiting.sort(key=lambda row: (row.remind_on is None, row.remind_on or date.max))
    paid = [row for row in rows if row.paid_on is not None]
    paid.sort(key=lambda row: row.paid_on or date.min, reverse=True)
    paid = paid[:_RECENT]
    money = currencies(fin)
    entries = {
        entry.id: view(fin, entry, money[entry.account_id])
        for entry in fin.repo.transactions_by_ids(
            fin.user_id, {row.payment_id for row in paid if row.payment_id is not None}
        )
    }
    return Payables(
        [_view(fin, row) for row in waiting],
        [_view(fin, row, entries.get(row.payment_id) if row.payment_id else None) for row in paid],
    )


def to_pay(fin: Finance, today: date) -> list[PayableView]:
    """O que lembrar de pagar: passou do dia e ainda não foi pago."""
    return [
        _view(fin, row)
        for row in fin.repo.payables(fin.user_id)
        if row.paid_on is None and row.remind_on is not None and row.remind_on <= today
    ]


def paid_by(fin: Finance, transaction_id: uuid.UUID) -> list[PayableView]:
    """As dívidas que este lançamento pagou."""
    return [
        _view(fin, row)
        for row in fin.repo.payables(fin.user_id)
        if row.payment_id == transaction_id
    ]


def _row(fin: Finance, payable_id: uuid.UUID) -> FinancePayableRow:
    row = fin.repo.payable(fin.user_id, payable_id)
    if row is None:
        raise FinanceNotFoundError("Esta dívida não foi encontrada.")
    return row


def _open(fin: Finance, payable_id: uuid.UUID) -> FinancePayableRow:
    row = _row(fin, payable_id)
    if row.paid_on is not None:
        raise FinanceConflictError("Esta já está paga. Desfaça antes.")
    return row


def _fill(fin: Finance, row: FinancePayableRow, data: PayableInput) -> None:
    who = _text(data.who, MAX_WHO, "A quem você deve")
    if not who:
        raise InvalidFinanceInputError("Diga a quem você deve.")
    if data.amount <= 0:
        raise InvalidFinanceInputError("Diga quanto você deve.")
    note = _text(data.note, MAX_NOTE, "O que foi")
    row.who = fin.seal(WHO, who)
    row.note = fin.seal(NOTE, note) if note else None
    row.amount, row.bought_on, row.remind_on = data.amount, data.bought_on, data.remind_on
    row.method = data.method


def _add(fin: Finance, data: PayableInput) -> FinancePayableRow:
    require_room(len(fin.repo.payables(fin.user_id)), 1, MAX_PAYABLES)
    row = FinancePayableRow(user_id=fin.user_id)
    _fill(fin, row, data)
    fin.repo.add_payable(row)
    return row


def create_payable(fin: Finance, data: PayableInput) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)
    row = _add(fin, data)
    fin.audit.record(fin.user_id, "finance.payable_created", "dinheiro a pagar")
    return row.id


def update_payable(fin: Finance, payable_id: uuid.UUID, data: PayableInput) -> None:
    fin.repo.lock_user(fin.user_id)
    _fill(fin, _open(fin, payable_id), data)
    fin.audit.record(fin.user_id, "finance.payable_updated", "dinheiro a pagar")


def delete_payable(fin: Finance, payable_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    fin.repo.delete_payable(_row(fin, payable_id))
    fin.audit.record(fin.user_id, "finance.payable_deleted", "dinheiro a pagar")


def _covered(fin: Finance) -> dict[uuid.UUID, Decimal]:
    """Lançamento → quanto dele já paga dívidas."""
    found: dict[uuid.UUID, Decimal] = defaultdict(Decimal)
    for row in fin.repo.payables(fin.user_id):
        if row.payment_id is not None:
            found[row.payment_id] += row.amount
    return found


def _pay(
    fin: Finance, row: FinancePayableRow, entry: FinanceTransactionRow, amount: Decimal | None
) -> None:
    if entry.amount >= 0 or entry.transfer_id is not None:
        raise FinanceConflictError("Escolha uma saída que não seja transferência entre contas.")
    if currencies(fin)[entry.account_id] is not Currency.BRL:
        raise FinanceConflictError("O pagamento precisa ser em reais.")
    room = -entry.amount - _covered(fin).get(entry.id, Decimal(0))
    paid = min(room, row.amount) if amount is None else amount
    if paid <= 0 or paid > room:
        raise FinanceConflictError("As dívidas somam mais que este pagamento.")
    if paid > row.amount:
        raise FinanceConflictError("O valor é maior do que você deve.")
    if paid < row.amount:
        fin.repo.add_payable(
            FinancePayableRow(
                user_id=fin.user_id,
                who=row.who,
                note=row.note,
                amount=row.amount - paid,
                bought_on=row.bought_on,
                remind_on=row.remind_on,
                method=row.method,
            )
        )
        row.amount = paid
    row.paid_on, row.payment_id = entry.posted_on, entry.id
    if entry.reference_on is None:
        entry.reference_on = row.bought_on


def pay(
    fin: Finance,
    payable_id: uuid.UUID,
    payment_id: uuid.UUID | None,
    today: date,
    method: Method | None = None,
) -> None:
    """`payment_id` nulo: pago em dinheiro ou fora do app. `method` nulo: fica o que estava."""
    fin.repo.lock_user(fin.user_id)
    row = _open(fin, payable_id)
    row.method = method or row.method
    if payment_id is None:
        row.paid_on = today
    else:
        entry = fin.repo.transaction(fin.user_id, payment_id)
        if entry is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        _pay(fin, row, entry, None)
    fin.audit.record(fin.user_id, "finance.payable_paid", "dinheiro a pagar")


def reopen(fin: Finance, payable_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, payable_id)
    if row.paid_on is None:
        raise FinanceConflictError("Esta ainda está a pagar.")
    row.paid_on = row.payment_id = None
    fin.audit.record(fin.user_id, "finance.payable_reopened", "dinheiro a pagar")


def set_debts(fin: Finance, entry: FinanceTransactionRow, wanted: Sequence[DebtInput]) -> None:
    """O lançamento passa a pagar exatamente estas. A que saiu da lista volta a ser devida."""
    if len(wanted) > MAX_DEBTS:
        raise InvalidFinanceInputError(f"Até {MAX_DEBTS} dívidas por pagamento.")
    ids = [item.id for item in wanted if item.id is not None]
    if len(set(ids)) != len(ids):
        raise InvalidFinanceInputError("A mesma dívida aparece duas vezes.")
    same = {item.id: item.amount for item in wanted if item.id is not None}
    kept = set()
    for row in fin.repo.payables(fin.user_id):
        if row.payment_id != entry.id:
            continue
        if same.get(row.id) == row.amount:
            kept.add(row.id)
        else:
            row.paid_on = row.payment_id = None
    for item in wanted:
        if item.id in kept:
            continue
        if item.id is not None:
            row = _open(fin, item.id)
        else:
            row = _add(fin, PayableInput(item.who or "", item.note, item.amount, item.bought_on))
        _pay(fin, row, entry, item.amount)


def check_payment(fin: Finance, entry: FinanceTransactionRow) -> None:
    """O valor mudou: o que ele paga ainda precisa caber."""
    if (covered := _covered(fin).get(entry.id)) is not None and covered > -entry.amount:
        raise FinanceConflictError(
            "As dívidas que este lançamento paga somam mais que ele. Tire uma antes."
        )


def entries_to_pay(
    fin: Finance, *, amount: Decimal, near: date, search: str
) -> list[TransactionView]:
    """As saídas que podem ter pago a dívida: as do mesmo valor antes, e as mais perto do dia."""
    money, covered = currencies(fin), _covered(fin)
    brl = {key for key, currency in money.items() if currency is Currency.BRL}
    rows = [
        row
        for row in fin.repo.transactions(fin.user_id, account_ids=brl)
        if row.transfer_id is None and -row.amount > covered.get(row.id, Decimal(0))
    ]
    rows.sort(key=lambda row: (-row.amount != amount, abs((row.posted_on - near).days)))
    wanted = normalize(search)
    digits = re.sub(r"\D", "", search) if re.fullmatch(r"[\d.,\s]+", search) else ""
    found: list[TransactionView] = []
    for row in rows:
        item = view(fin, row, Currency.BRL)
        value = f"{abs(row.amount):.2f}".replace(".", "")
        if wanted in normalize(f"{item.description} {item.title or ''}") or (
            digits and value.startswith(digits)
        ):
            found.append(item)
            if len(found) == _ENTRIES:
                break
    return found
