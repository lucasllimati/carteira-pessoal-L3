"""O que o extrato mostra de caixinha e ainda não entrou em nenhuma: guardou ou tirou.

O extrato não diz o nome da caixinha: a pessoa escolhe (com uma só daquele banco, já vem
escolhida) e o movimento entra nela como aporte ou resgate. Nada entra sozinho.

- Só depois do último saldo informado da caixinha: antes dele, o saldo já inclui o movimento.
- A chave do movimento sai do lançamento, então ele entra numa caixinha só, uma vez só; apagar
  o movimento no histórico da caixinha o traz de volta para a lista.
"""

import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.adapters.persistence.repositories import HoldingRepository
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.transactions import TransactionView, view
from carteira.application.holdings import ENTRY_LABEL, HoldingView, list_holdings
from carteira.application.limits import MAX_HOLDING_ENTRIES_PER_USER, require_room
from carteira.domain.brokers import broker_in_file
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.savings import (
    BOX_TEXTS,
    STORED_CATEGORY,
    TAKEN_CATEGORY,
    find_box,
)
from carteira.domain.finance.text import normalize
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.money import Currency, Money

MAX_SHOWN = 100


@dataclass(frozen=True, slots=True)
class BoxMove:
    transaction: TransactionView
    box_ids: list[uuid.UUID]  # as que ainda não têm este movimento no saldo
    box_id: uuid.UUID | None  # a única daquele banco


@dataclass(frozen=True, slots=True)
class BoxMoves:
    boxes: list[HoldingView]
    moves: list[BoxMove]  # do mais novo


def _boxes(holdings: HoldingRepository, user_id: uuid.UUID) -> list[HoldingView]:
    return [
        v
        for v in list_holdings(holdings, user_id)
        if v.is_box and not v.summary.closed and v.entries
    ]


def _counted_until(box: HoldingView) -> date:
    """Até quando o saldo dela já inclui tudo."""
    return box.summary.as_of or min(item.entry.entry_date for item in box.entries)


def _key(row: FinanceTransactionRow) -> str:
    return hashlib.sha256(f"box-move|{row.account_id}|{row.dedupe_key}".encode()).hexdigest()


class _Book:
    """As contas em reais que não são cartão e o que nelas é caixinha."""

    def __init__(self, fin: Finance) -> None:
        self._fin = fin
        self.banks = {
            a.id: broker_in_file(a.institution or a.name)
            for a in fin.repo.accounts(fin.user_id)
            if a.currency == Currency.BRL.value and a.kind != AccountKind.CREDIT_CARD.value
        }
        self._categories = {
            c.id
            for c in fin.repo.categories(fin.user_id)
            if c.is_neutral and c.name in {STORED_CATEGORY, TAKEN_CATEGORY}
        }

    def is_move(self, row: FinanceTransactionRow) -> bool:
        if row.transfer_id is not None or row.account_id not in self.banks or row.amount == 0:
            return False
        if row.category_id in self._categories:
            return True
        text = normalize(self._fin.open(DESCRIPTION, row.description))
        return find_box(BOX_TEXTS, text, row.amount) is not None


def box_moves(fin: Finance, holdings: HoldingRepository) -> BoxMoves:
    boxes = _boxes(holdings, fin.user_id)
    book = _Book(fin)
    if not boxes or not book.banks:
        return BoxMoves(boxes, [])
    until = {box.id: _counted_until(box) for box in boxes}
    rows = [
        row
        for row in fin.repo.transactions(
            fin.user_id, start=min(until.values()), account_ids=book.banks
        )
        if row.posted_on > min(until.values()) and book.is_move(row)
    ]
    done = holdings.existing_entry_keys(fin.user_id, [_key(row) for row in rows])
    waiting = [row for row in rows if _key(row) not in done]
    waiting.sort(key=lambda row: (row.posted_on, str(row.id)), reverse=True)
    moves = []
    for row in waiting[:MAX_SHOWN]:
        fits = [box for box in boxes if row.posted_on > until[box.id]]
        bank = book.banks[row.account_id]
        same = [box.id for box in fits if broker_in_file(box.institution or "") == bank]
        moves.append(
            BoxMove(
                view(fin, row, Currency.BRL),
                [box.id for box in fits],
                same[0] if len(same) == 1 else None,
            )
        )
    return BoxMoves(boxes, moves)


def apply_box_move(
    fin: Finance,
    holdings: HoldingRepository,
    writer: Callable[[uuid.UUID], HoldingRepository],
    transaction_id: uuid.UUID,
    box_id: uuid.UUID,
) -> None:
    """`holdings` lê a pessoa inteira; `writer` grava na carteira da caixinha."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    box = next((b for b in _boxes(holdings, fin.user_id) if b.id == box_id), None)
    stored = holdings.get(fin.user_id, box_id)
    if box is None or stored is None:
        raise FinanceNotFoundError("Caixinha não encontrada.")
    if not _Book(fin).is_move(row):
        raise FinanceConflictError("Este lançamento não é de caixinha.")
    if row.posted_on <= _counted_until(box):
        raise FinanceConflictError(
            "O último saldo desta caixinha é deste dia ou de depois: ele já inclui o movimento."
        )
    key = _key(row)
    if holdings.existing_entry_keys(fin.user_id, [key]):
        raise FinanceConflictError("Este movimento já está numa caixinha.")
    require_room(holdings.count_entries(fin.user_id), 1, MAX_HOLDING_ENTRIES_PER_USER)
    kind = HoldingEntryKind.DEPOSIT if row.amount < 0 else HoldingEntryKind.WITHDRAWAL
    entry = HoldingEntry(row.posted_on, kind, Money(abs(row.amount), Currency.BRL))
    writer(stored.portfolio_id).add_entries(fin.user_id, None, [(box_id, entry, key)])
    fin.audit.record(
        fin.user_id,
        "holding.entry_added",
        f"{box.name}: {ENTRY_LABEL[kind]} em {row.posted_on:%d/%m/%Y}",
    )
