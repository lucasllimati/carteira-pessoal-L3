"""Acerto com a pessoa: um Pix que paga vários gastos de uma vez.

- **De quem é** (`assign`): vários gastos, de qualquer conta ou cartão, ficam de uma pessoa só.
- **Acerto** (`settle`): a entrada (ou um crédito que sobrou) paga, na ordem dada, o que se
  marcou em A receber. Tudo ou nada. Pagou menos: o resto continua a receber.
- **Compra toda:** quem paga de uma vez uma compra parcelada adianta parcelas que ainda não
  chegaram. O adiantado vira crédito preso à compra, e `cover_installments` o gasta em cada
  parcela que a fatura traz.
- **Sobra:** crédito da pessoa, que sai da renda e espera o próximo gasto, ou renda, como veio.

O crédito (`finance_income_credits`) desconta da entrada como um reembolso: não é renda até a
pessoa dizer que é.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import (
    FinanceIncomeCreditRow,
    FinanceReceivableRow,
    FinanceTransactionRow,
)
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.receivables import (
    MAX_WHO,
    WHO,
    ReceivableInput,
    create_receivable,
    owed_now,
)
from carteira.application.finance.reconciliation import (
    PAID_BY,
    link_reimbursement,
    share_expense,
)
from carteira.application.finance.transactions import currencies
from carteira.application.limits import require_room
from carteira.domain.finance.cards import Installment, read_installment
from carteira.domain.money import Currency

CREDIT_WHO = "finance_income_credits.who"
MAX_ITEMS = 100
MAX_CREDITS = 500
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class SettleItem:
    """O que pagar: um lembrete ou o que falta, sem dono, de um gasto dividido."""

    receivable_id: uuid.UUID | None
    expense_id: uuid.UUID | None
    amount: Decimal | None = None  # nulo: tudo o que falta e couber
    whole: bool = False  # a compra parcelada inteira, não só esta parcela


@dataclass(frozen=True, slots=True)
class Settled:
    paid: Decimal
    advanced: Decimal  # crédito para as próximas parcelas
    left: Decimal  # o que sobrou da entrada
    kept: bool  # a sobra ficou como crédito da pessoa


@dataclass(frozen=True, slots=True)
class CreditView:
    id: uuid.UUID
    who: str
    amount: Decimal
    income_id: uuid.UUID
    received_on: date
    purchase: str | None  # a compra parcelada a que está preso


def _who(raw: str | None) -> str:
    text = " ".join((raw or "").split())
    if not text:
        raise InvalidFinanceInputError("Diga de quem é.")
    if len(text) > MAX_WHO:
        raise InvalidFinanceInputError(f"De quem é: até {MAX_WHO} caracteres.")
    return text


def assign(fin: Finance, who: str, expense_ids: Collection[uuid.UUID], remind_on: date) -> None:
    """Os gastos são desta pessoa: saem do que é seu e entram em A receber. O que já estava
    dividido mantém a sua parte. Todos ou nenhum."""
    fin.repo.lock_user(fin.user_id)
    name = _who(who)
    for expense_id in dict.fromkeys(expense_ids):
        row = fin.repo.transaction(fin.user_id, expense_id)
        if row is None:
            raise FinanceNotFoundError("Lançamento não encontrado.")
        if row.own_share is None:
            share_expense(fin, expense_id, _ZERO)
        create_receivable(fin, ReceivableInput(name, None, None, remind_on), expense_id)


class _Source:
    """De onde sai o dinheiro do acerto: a entrada ou um crédito dela que já existia."""

    def __init__(
        self, fin: Finance, income: FinanceTransactionRow, credit: FinanceIncomeCreditRow | None
    ) -> None:
        self.fin, self.income, self.credit = fin, income, credit
        linked = fin.repo.linked_amounts(fin.user_id).get(income.id, _ZERO)
        self.left = credit.amount if credit else income.amount + linked

    def take(self, value: Decimal) -> None:
        self.left -= value
        if self.credit is not None:
            self.fin.repo.spend_income_credit(self.credit, value)

    def pay(self, expense_id: uuid.UUID, value: Decimal, who: str | None) -> None:
        """Liga `value` ao gasto; a mesma dupla de novo só aumenta a ligação."""
        self.take(value)
        _reimburse(self.fin, expense_id, self.income.id, value, who)

    def keep(
        self,
        who: str,
        value: Decimal,
        *,
        purchase_id: uuid.UUID | None = None,
        paid: uuid.UUID | None = None,
    ) -> None:
        self.take(value)
        require_room(len(self.fin.repo.income_credits(self.fin.user_id)), 1, MAX_CREDITS)
        self.fin.repo.add_income_credit(
            FinanceIncomeCreditRow(
                user_id=self.fin.user_id,
                income_id=self.income.id,
                purchase_id=purchase_id,
                receivable_id=paid,
                who=self.fin.seal(CREDIT_WHO, who),
                amount=value,
                is_spent=paid is not None,
            )
        )


def _reimburse(
    fin: Finance, expense_id: uuid.UUID, income_id: uuid.UUID, value: Decimal, who: str | None
) -> None:
    for link in fin.repo.reimbursements(fin.user_id):
        if link.expense_id == expense_id and link.income_id == income_id:
            link.amount += value
            if link.who is None and who:
                link.who = fin.seal(PAID_BY, who)
            return
    link_reimbursement(fin, expense_id, income_id, value, who)


def _source(fin: Finance, income_id: uuid.UUID | None, credit_id: uuid.UUID | None) -> _Source:
    credit = None
    if credit_id is not None:
        credit = _credit(fin, credit_id)
        income_id = credit.income_id
    income = fin.repo.transaction(fin.user_id, income_id) if income_id else None
    if income is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if income.amount <= 0 or income.transfer_id is not None:
        raise FinanceConflictError("O acerto parte de uma entrada que não seja transferência.")
    if currencies(fin)[income.account_id] is not Currency.BRL:
        raise FinanceConflictError("O acerto é só com entradas em reais.")
    return _Source(fin, income, credit)


def settle(
    fin: Finance,
    items: Sequence[SettleItem],
    today: date,
    *,
    income_id: uuid.UUID | None = None,
    credit_id: uuid.UUID | None = None,
    keep_for: str | None = None,
) -> Settled:
    """Paga os marcados, na ordem. `keep_for`: a sobra fica como crédito desta pessoa."""
    fin.repo.lock_user(fin.user_id)
    source = _source(fin, income_id, credit_id)
    paid, whole = _ZERO, []
    rows = {row.id: row for row in fin.repo.receivables(fin.user_id)}
    for item in items:
        row = rows.get(item.receivable_id) if item.receivable_id else None
        if item.receivable_id is not None and row is None:
            raise FinanceNotFoundError("Lembrete não encontrado.")
        expense_id = row.expense_id if row else item.expense_id
        owed = owed_now(fin, row, expense_id)
        value = min(owed, source.left) if item.amount is None else item.amount
        if value <= 0 or value > min(owed, source.left):
            raise FinanceConflictError(
                "O dinheiro não chega para tudo o que foi marcado. Atualize a tela e confira."
            )
        if item.whole:
            whole.append(_advance(fin, row, expense_id))
        if expense_id is not None:
            source.pay(expense_id, value, fin.open(WHO, row.who) if row else keep_for)
            _less(fin, row, owed - value)
        elif row is not None:
            _pay_loan(source, row, value, owed, today)
        paid += value
    advanced = _ZERO
    for who, purchase_id, wanted in whole:
        value = min(wanted, source.left)
        if value > 0:
            source.keep(who, value, purchase_id=purchase_id)
            advanced += value
    cover_installments(fin)
    left, kept = source.left, False
    if left > 0 and keep_for is not None and source.credit is None:
        source.keep(_who(keep_for), left)
        kept = True
    fin.audit.record(fin.user_id, "finance.settled", "acerto com uma pessoa")
    return Settled(paid, advanced, left, kept)


def _less(fin: Finance, row: FinanceReceivableRow | None, rest: Decimal) -> None:
    """A parte marcada diminui com o que voltou. Sem parte marcada, o que falta é derivado."""
    if row is None or row.share is None:
        return
    if rest > 0:
        row.share = rest
    else:
        fin.repo.delete_receivable(row)


def _pay_loan(
    source: _Source, row: FinanceReceivableRow, value: Decimal, owed: Decimal, today: date
) -> None:
    """O avulso não é um gasto: a parte da entrada que o pagou só deixa de ser renda."""
    if row.monthly:
        raise FinanceConflictError("O que se repete todo mês se marca em “Já recebi”.")
    source.keep(source.fin.open(WHO, row.who), value, paid=row.id)
    if value < owed:
        row.amount = owed - value
    else:
        row.settled_on, row.income_id = min(source.income.posted_on, today), source.income.id


def _advance(
    fin: Finance, row: FinanceReceivableRow | None, expense_id: uuid.UUID | None
) -> tuple[str, uuid.UUID, Decimal]:
    """(de quem, a compra, quanto valem as parcelas que ainda vêm)."""
    expense = fin.repo.transaction(fin.user_id, expense_id) if expense_id else None
    parcel = _parcel(fin, expense) if expense else None
    if row is None or expense is None or parcel is None:
        raise FinanceConflictError("Só uma compra parcelada, com dono, se paga inteira.")
    each = -expense.amount - (expense.own_share or _ZERO)
    return fin.open(WHO, row.who), expense.id, each * (parcel.total - parcel.number)


def _parcel(fin: Finance, row: FinanceTransactionRow) -> Installment | None:
    return read_installment(fin.open(DESCRIPTION, row.description)) if row.amount < 0 else None


def cover_installments(fin: Finance) -> int:
    """As parcelas que chegaram depois de a pessoa pagar a compra toda saem do crédito dela.
    Uma por número: outra compra igual, na mesma loja, continua a receber."""
    waiting = [c for c in fin.repo.income_credits(fin.user_id) if not c.is_spent]
    covered = 0
    for credit in waiting:
        if credit.purchase_id is None:
            continue
        bought = fin.repo.transaction(fin.user_id, credit.purchase_id)
        parcel = _parcel(fin, bought) if bought else None
        if bought is None or parcel is None:
            continue
        own = bought.own_share or _ZERO
        coming: dict[int, FinanceTransactionRow] = {}
        for row in fin.repo.transactions(
            fin.user_id, start=bought.posted_on, account_id=bought.account_id
        ):
            found = _parcel(fin, row)
            if (
                found is None
                or (found.base, found.total) != (parcel.base, parcel.total)
                or found.number <= parcel.number
                or row.transfer_id is not None
            ):
                continue
            best = coming.get(found.number)
            if best is None or _far(row, bought) < _far(best, bought):
                coming[found.number] = row
        left = credit.amount
        for number, row in sorted(coming.items()):
            if left <= 0:
                break
            value = _cover(fin, credit, row, own, left)
            left -= value
            covered += value > 0
            if left > 0:
                # A próxima começa daqui; paga a última, o centavo que sobrar é crédito comum.
                credit.purchase_id = row.id if number < parcel.total else None
    return covered


def _far(row: FinanceTransactionRow, bought: FinanceTransactionRow) -> Decimal:
    return abs(row.amount - bought.amount)


def _cover(
    fin: Finance,
    credit: FinanceIncomeCreditRow,
    row: FinanceTransactionRow,
    own: Decimal,
    left: Decimal,
) -> Decimal:
    returned = fin.repo.linked_amounts(fin.user_id).get(row.id, _ZERO)
    if row.own_share is None:
        if returned > 0:
            return _ZERO  # a pessoa já disse quem pagou esta
        share_expense(fin, row.id, min(own, -row.amount - Decimal("0.01")))
    owed = -row.amount - returned - (row.own_share or _ZERO)
    value = min(owed, left)
    if value <= 0:
        return _ZERO
    who, income_id = fin.open(CREDIT_WHO, credit.who), credit.income_id
    fin.repo.spend_income_credit(credit, value)
    _reimburse(fin, row.id, income_id, value, who)
    has_owner = any(r.expense_id == row.id for r in fin.repo.receivables(fin.user_id))
    if value < owed and not has_owner:
        create_receivable(fin, ReceivableInput(who, None, None, row.posted_on), row.id)
    return value


def _credit(fin: Finance, credit_id: uuid.UUID) -> FinanceIncomeCreditRow:
    for row in fin.repo.income_credits(fin.user_id):
        if row.id == credit_id and not row.is_spent:
            return row
    raise FinanceNotFoundError("Crédito não encontrado.")


def open_credits(fin: Finance) -> list[CreditView]:
    """O que as pessoas adiantaram e ainda não foi usado."""
    rows = [row for row in fin.repo.income_credits(fin.user_id) if not row.is_spent]
    ids = {row.income_id for row in rows} | {row.purchase_id for row in rows if row.purchase_id}
    entries = {row.id: row for row in fin.repo.transactions_by_ids(fin.user_id, ids)}
    found = []
    for row in rows:
        bought = entries.get(row.purchase_id) if row.purchase_id else None
        parcel = _parcel(fin, bought) if bought else None
        found.append(
            CreditView(
                row.id,
                fin.open(CREDIT_WHO, row.who),
                row.amount,
                row.income_id,
                entries[row.income_id].posted_on,
                parcel.base if parcel else None,
            )
        )
    return found


def release_credit(fin: Finance, credit_id: uuid.UUID) -> None:
    """Não era adiantamento: a parte volta a ser da entrada, com a categoria dela."""
    fin.repo.lock_user(fin.user_id)
    row = _credit(fin, credit_id)
    fin.repo.spend_income_credit(row, row.amount)
    fin.audit.record(fin.user_id, "finance.settled", "crédito de uma pessoa desfeito")
