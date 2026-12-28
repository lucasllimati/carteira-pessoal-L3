"""Pago com a caixinha: que compras cada resgate pagou.

O resgate continua fora da renda e a compra continua sendo gasto: a ligação só conta de onde
veio o dinheiro, e quanto do mês saiu do que estava guardado. Um resgate paga várias compras
(ou a fatura do cartão); uma compra é de um resgate só. O app sugere pelo valor
(`domain/finance/box_uses.py`), e a pessoa confirma ou escolhe outras.
"""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.box_uses import DAYS, Movement, suggest_uses
from carteira.domain.finance.categories import ADJUSTMENT_CATEGORY
from carteira.domain.finance.savings import BOX_TEXTS, find_box
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

MAX_USES = 30
# Onde a pessoa escolhe à mão, em dias a partir do resgate.
_BEFORE, _AFTER = timedelta(days=5), timedelta(days=15)


@dataclass(frozen=True, slots=True)
class BoxUse:
    withdrawal: TransactionView
    expenses: list[TransactionView]
    suggested: bool  # o app achou; a pessoa ainda não confirmou


@dataclass(frozen=True, slots=True)
class BoxUses:
    items: list[BoxUse]
    covered: Decimal  # do que já foi ligado, quanto dos gastos veio da caixinha


class BoxBook:
    """As contas em reais, menos cartão, e o que nelas é caixinha."""

    def __init__(self, fin: Finance) -> None:
        self._fin = fin
        self._accounts = {
            a.id
            for a in fin.repo.accounts(fin.user_id)
            if a.currency == Currency.BRL.value and a.kind != AccountKind.CREDIT_CARD.value
        }
        categories = fin.repo.categories(fin.user_id)
        self._neutral = {c.id for c in categories if c.is_neutral}
        # Um ajuste de saldo que entra não é dinheiro que voltou da caixinha.
        self._adjustments = {c.id for c in categories if c.name == ADJUSTMENT_CATEGORY}

    def _box(self, row: FinanceTransactionRow) -> bool:
        text = normalize(self._fin.open(DESCRIPTION, row.description))
        return find_box(BOX_TEXTS, text, row.amount) is not None

    def is_withdrawal(self, row: FinanceTransactionRow) -> bool:
        """Voltou da caixinha ou de um investimento: pelo texto ou pela categoria."""
        return (
            row.amount > 0
            and row.transfer_id is None
            and row.account_id in self._accounts
            and row.category_id not in self._adjustments
            and (row.category_id in self._neutral or self._box(row))
        )

    def is_spend(self, row: FinanceTransactionRow) -> bool:
        """Compra, conta paga ou fatura (que é transferência): não o que foi guardado."""
        return (
            row.amount < 0
            and row.account_id in self._accounts
            and (row.transfer_id is not None or row.category_id not in self._neutral)
            and not self._box(row)
        )


def _by_withdrawal(fin: Finance) -> dict[uuid.UUID, list[uuid.UUID]]:
    found: dict[uuid.UUID, list[uuid.UUID]] = {}
    for row in fin.repo.box_uses(fin.user_id):
        found.setdefault(row.withdrawal_id, []).append(row.expense_id)
    return found


def _movements(rows: Iterable[FinanceTransactionRow]) -> list[Movement]:
    return [Movement(row.id, row.posted_on, abs(row.amount)) for row in rows]


def _suggested(
    withdrawals: list[FinanceTransactionRow],
    spends: list[FinanceTransactionRow],
    taken: Collection[uuid.UUID],
) -> Mapping[uuid.UUID, tuple[uuid.UUID, ...]]:
    """Por conta: o dinheiro volta para a conta de onde a compra sai."""
    found: dict[uuid.UUID, tuple[uuid.UUID, ...]] = {}
    for account in {row.account_id for row in withdrawals}:
        found |= suggest_uses(
            _movements(r for r in withdrawals if r.account_id == account),
            _movements(r for r in spends if r.account_id == account and r.id not in taken),
        )
    return found


def _near(fin: Finance, month: YearMonth) -> Sequence[FinanceTransactionRow]:
    """O mês com a janela dos dois lados: o resgate do mês vizinho também disputa a compra."""
    reach = timedelta(days=max(abs(DAYS.start), DAYS.stop))
    first, last = month.first_day(), month.last_day()
    return fin.repo.transactions(fin.user_id, start=first - reach, end=last + reach)


def _guesses(
    fin: Finance,
    book: BoxBook,
    near: Sequence[FinanceTransactionRow],
    used: Mapping[uuid.UUID, Collection[uuid.UUID]],
) -> Mapping[uuid.UUID, tuple[uuid.UUID, ...]]:
    """Só com o que está livre: nem ligado aqui, nem escolhido no caminho do dinheiro."""
    paid = fin.repo.paid_by(fin.user_id)
    busy = set(used) | {source for _, source in paid}
    taken = {key for keys in used.values() for key in keys} | {key for key, _ in paid}
    return _suggested(
        [row for row in near if row.id not in busy and book.is_withdrawal(row)],
        [row for row in near if book.is_spend(row)],
        taken,
    )


def guessed(fin: Finance, month: YearMonth) -> dict[uuid.UUID, uuid.UUID]:
    """Compra -> resgate que o app acha que a pagou, sem a pessoa confirmar."""
    found = _guesses(fin, BoxBook(fin), _near(fin, month), _by_withdrawal(fin))
    return {key: withdrawal for withdrawal, keys in found.items() for key in keys}


def box_uses(fin: Finance, month: YearMonth) -> BoxUses:
    first, last = month.first_day(), month.last_day()
    book, money = BoxBook(fin), currencies(fin)
    near = _near(fin, month)
    linked = fin.repo.linked_amounts(fin.user_id)
    withdrawals = [row for row in near if book.is_withdrawal(row)]
    if not withdrawals:
        return BoxUses([], Decimal(0))
    used = _by_withdrawal(fin)
    guesses = _guesses(fin, book, near, used)
    rows = {row.id: row for row in near}
    missing = {key for row in withdrawals for key in used.get(row.id, ()) if key not in rows}
    rows |= {row.id: row for row in fin.repo.transactions_by_ids(fin.user_id, missing)}

    items, covered = [], Decimal(0)
    for row in withdrawals:
        if not first <= row.posted_on <= last:
            continue
        keys = used.get(row.id) or list(guesses.get(row.id, ()))
        expenses = [rows[key] for key in keys if key in rows]
        if row.id in used:
            covered += min(row.amount, sum((abs(e.amount) for e in expenses), Decimal(0)))
        items.append(
            BoxUse(
                view(fin, row, money[row.account_id], linked),
                [view(fin, e, money[e.account_id], linked) for e in expenses],
                suggested=row.id not in used and bool(expenses),
            )
        )
    return BoxUses(items, covered)


def _withdrawal(fin: Finance, book: BoxBook, withdrawal_id: uuid.UUID) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, withdrawal_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if not book.is_withdrawal(row):
        raise FinanceConflictError("Este lançamento não é um resgate da caixinha.")
    return row


def options(fin: Finance, withdrawal_id: uuid.UUID) -> list[TransactionView]:
    """As saídas perto do resgate que ele pode ter pago, as já ligadas a ele incluídas."""
    book, money = BoxBook(fin), currencies(fin)
    taken = _withdrawal(fin, book, withdrawal_id)
    others = {
        row.expense_id
        for row in fin.repo.box_uses(fin.user_id)
        if row.withdrawal_id != withdrawal_id
    }
    linked = fin.repo.linked_amounts(fin.user_id)
    return [
        view(fin, row, money[row.account_id], linked)
        for row in fin.repo.transactions(
            fin.user_id,
            start=taken.posted_on - _BEFORE,
            end=taken.posted_on + _AFTER,
            account_id=taken.account_id,
        )
        if row.id not in others and book.is_spend(row)
    ]


def set_uses(fin: Finance, withdrawal_id: uuid.UUID, expense_ids: Collection[uuid.UUID]) -> None:
    """Estas compras foram pagas por este resgate, no lugar das de antes; vazio desfaz."""
    fin.repo.lock_user(fin.user_id)
    book = BoxBook(fin)
    taken = _withdrawal(fin, book, withdrawal_id)
    wanted = set(expense_ids)
    found = {row.id: row for row in fin.repo.transactions_by_ids(fin.user_id, wanted)}
    if len(found) != len(wanted):
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if any(row.account_id != taken.account_id or not book.is_spend(row) for row in found.values()):
        raise FinanceConflictError("Escolha só compras e contas pagas pela mesma conta.")
    if any(
        row.expense_id in wanted and row.withdrawal_id != withdrawal_id
        for row in fin.repo.box_uses(fin.user_id)
    ):
        raise FinanceConflictError("Uma dessas compras já está ligada a outro resgate.")
    fin.repo.set_box_uses(fin.user_id, withdrawal_id, wanted)
    fin.audit.record(fin.user_id, "finance.box_uses_set", "compras pagas com a caixinha")
