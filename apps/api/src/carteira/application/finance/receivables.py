"""A receber: quem deve à pessoa, quanto e quando lembrar de cobrar.

Duas origens:

- **gasto dividido** (`own_share`): o valor é o que ainda falta voltar, derivado dos reembolsos
  ligados. O lembrete só guarda quem e quando; ligar a entrada ao gasto quita sozinho.
- **avulso:** dinheiro emprestado que não está num lançamento (em mãos, ou de antes do app). O
  valor é o que a pessoa digita, em reais, e ela diz quando recebeu. Pode repetir todo mês: ao
  receber, o lembrete vai para o mês seguinte.

Nada aqui muda saldo, renda ou gasto. Quem deve e o motivo ficam cifrados. O app não cobra
ninguém: só lembra a pessoa.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceReceivableRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.money import Currency

WHO = "finance_receivables.who"
NOTE = "finance_receivables.note"
MAX_RECEIVABLES = 300
MAX_WHO = 60
MAX_NOTE = 120
_RECENT = 10


@dataclass(frozen=True, slots=True)
class ReceivableInput:
    who: str
    note: str | None
    amount: Decimal | None  # só do avulso
    remind_on: date
    monthly: bool = False


@dataclass(frozen=True, slots=True)
class ReceivableView:
    id: uuid.UUID | None  # nulo: gasto dividido ainda sem lembrete
    who: str | None
    note: str | None
    amount: Decimal  # o que falta
    currency: Currency
    remind_on: date | None
    monthly: bool
    settled_on: date | None
    expense: TransactionView | None


@dataclass(frozen=True, slots=True)
class Receivables:
    open: list[ReceivableView]  # a cobrar antes em cima; sem lembrete no fim
    received: list[ReceivableView]  # os últimos avulsos recebidos


def _missing(fin: Finance) -> dict[uuid.UUID, tuple[TransactionView, Decimal]]:
    """Os gastos divididos que ainda não voltaram inteiros, de todos os meses."""
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    found = {}
    for row in fin.repo.shared_expenses(fin.user_id):
        left = abs(row.amount + linked.get(row.id, Decimal(0))) - (row.own_share or Decimal(0))
        if left > 0:
            found[row.id] = (view(fin, row, money[row.account_id], linked), left)
    return found


def _view(
    fin: Finance, row: FinanceReceivableRow, expense: TransactionView | None, amount: Decimal
) -> ReceivableView:
    return ReceivableView(
        id=row.id,
        who=fin.open(WHO, row.who),
        note=fin.open(NOTE, row.note) if row.note else None,
        amount=amount,
        currency=expense.amount.currency if expense else Currency.BRL,
        remind_on=row.remind_on,
        monthly=row.monthly,
        settled_on=row.settled_on,
        expense=expense,
    )


def list_receivables(fin: Finance) -> Receivables:
    missing = _missing(fin)
    waiting, received = [], []
    for row in fin.repo.receivables(fin.user_id):
        if row.expense_id is not None:
            # Já voltou, ou a divisão foi desfeita: não há o que cobrar.
            if (owed := missing.pop(row.expense_id, None)) is not None:
                waiting.append(_view(fin, row, *owed))
        elif row.settled_on is None:
            waiting.append(_view(fin, row, None, row.amount or Decimal(0)))
        else:
            received.append(row)
    waiting += [
        ReceivableView(
            id=None,
            who=None,
            note=None,
            amount=left,
            currency=item.amount.currency,
            remind_on=None,
            monthly=False,
            settled_on=None,
            expense=item,
        )
        for item, left in missing.values()
    ]
    waiting.sort(key=lambda v: (v.remind_on is None, v.remind_on or date.max))
    received.sort(key=lambda row: row.settled_on or date.min, reverse=True)
    return Receivables(
        waiting, [_view(fin, row, None, row.amount or Decimal(0)) for row in received[:_RECENT]]
    )


def total_owed(fin: Finance) -> Decimal:
    """Tudo o que falta receber em reais, sem decifrar nada."""
    linked = fin.repo.linked_amounts(fin.user_id)
    money = currencies(fin)
    split = sum(
        (
            max(
                abs(row.amount + linked.get(row.id, Decimal(0))) - (row.own_share or Decimal(0)),
                Decimal(0),
            )
            for row in fin.repo.shared_expenses(fin.user_id)
            if money[row.account_id] is Currency.BRL
        ),
        Decimal(0),
    )
    loose = (
        row.amount or Decimal(0)
        for row in fin.repo.receivables(fin.user_id)
        if row.expense_id is None and row.settled_on is None
    )
    return sum(loose, split)


def reminder_days(fin: Finance, start: date, end: date) -> list[date]:
    """Os dias de lembrete em aberto no período (para o aviso no celular, que não diz quem)."""
    rows: Sequence[FinanceReceivableRow] = [
        row
        for row in fin.repo.receivables(fin.user_id)
        if row.settled_on is None and start <= row.remind_on <= end
    ]
    if not rows:
        return []
    missing = _missing(fin) if any(row.expense_id for row in rows) else {}
    return sorted(
        {row.remind_on for row in rows if row.expense_id is None or row.expense_id in missing}
    )


def _text(raw: str | None, limit: int, label: str) -> str:
    text = " ".join((raw or "").split())
    if len(text) > limit:
        raise InvalidFinanceInputError(f"{label}: até {limit} caracteres.")
    return text


def _fill(fin: Finance, row: FinanceReceivableRow, data: ReceivableInput) -> None:
    who = _text(data.who, MAX_WHO, "Quem deve")
    if not who:
        raise InvalidFinanceInputError("Diga quem te deve.")
    note = _text(data.note, MAX_NOTE, "Motivo")
    if row.expense_id is None:
        if data.amount is None or data.amount <= 0:
            raise InvalidFinanceInputError("Diga quanto falta receber.")
        row.amount, row.monthly = data.amount, data.monthly
    else:
        row.monthly = False
    row.who = fin.seal(WHO, who)
    row.note = fin.seal(NOTE, note) if note else None
    row.remind_on = data.remind_on


def _row(fin: Finance, receivable_id: uuid.UUID) -> FinanceReceivableRow:
    row = fin.repo.receivable(fin.user_id, receivable_id)
    if row is None:
        raise FinanceNotFoundError("Lembrete não encontrado.")
    return row


def create_receivable(
    fin: Finance, data: ReceivableInput, expense_id: uuid.UUID | None
) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)
    rows = fin.repo.receivables(fin.user_id)
    require_room(len(rows), 1, MAX_RECEIVABLES)
    if expense_id is not None:
        if fin.repo.transaction(fin.user_id, expense_id) is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        if any(row.expense_id == expense_id for row in rows):
            raise FinanceConflictError("Este gasto já tem um lembrete.")
        if expense_id not in _missing(fin):
            raise FinanceConflictError("Não falta receber nada deste gasto.")
    row = FinanceReceivableRow(user_id=fin.user_id, expense_id=expense_id)
    _fill(fin, row, data)
    fin.repo.add_receivable(row)
    fin.audit.record(fin.user_id, "finance.receivable_created", "dinheiro a receber")
    return row.id


def update_receivable(fin: Finance, receivable_id: uuid.UUID, data: ReceivableInput) -> None:
    fin.repo.lock_user(fin.user_id)
    _fill(fin, _row(fin, receivable_id), data)
    fin.audit.record(fin.user_id, "finance.receivable_updated", "dinheiro a receber")


def receive(fin: Finance, receivable_id: uuid.UUID, today: date) -> None:
    """Recebeu o avulso: quita, ou passa o de todo mês para o mês seguinte."""
    fin.repo.lock_user(fin.user_id)
    row = _row(fin, receivable_id)
    if row.expense_id is not None:
        raise FinanceConflictError("Este vem de um gasto dividido: ligue a entrada em Conciliar.")
    if row.settled_on is not None:
        raise FinanceConflictError("Este já foi recebido.")
    if row.monthly:
        following = YearMonth.from_date(row.remind_on).next()
        day = min(row.remind_on.day, following.last_day().day)
        row.remind_on = following.first_day().replace(day=day)
    else:
        row.settled_on = today
    fin.audit.record(fin.user_id, "finance.receivable_received", "dinheiro recebido")


def reopen(fin: Finance, receivable_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    _row(fin, receivable_id).settled_on = None
    fin.audit.record(fin.user_id, "finance.receivable_updated", "dinheiro a receber")


def delete_receivable(fin: Finance, receivable_id: uuid.UUID) -> None:
    fin.repo.delete_receivable(_row(fin, receivable_id))
    fin.audit.record(fin.user_id, "finance.receivable_deleted", "dinheiro a receber")
