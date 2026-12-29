"""Lançamentos que já entraram duas vezes (`domain/finance/duplicates`), mês a mês.

- **Apagar o repetido:** o que fica recebe o que só o outro tinha (categoria escolhida, nome,
  observação e etiquetas), e o repetido vai para a lixeira de 30 dias. Com devolução, divisão ou
  comprovante no repetido, recusa: a ligação se perderia.
- **São diferentes:** os dois ficam conferidos, e o aviso não volta.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import (
    DESCRIPTION,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.tags import clean_tags
from carteira.application.finance.transactions import (
    TransactionView,
    currencies,
    delete_transaction,
    refuse_if_closed,
    view,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.cards import read_installment
from carteira.domain.finance.duplicates import BANK, MANUAL, Known, repeated
from carteira.domain.finance.text import normalize
from carteira.domain.finance.typed import SAME_DAYS

_CHANGED = "Estes dois mudaram. Atualize a tela e confira."


@dataclass(frozen=True, slots=True)
class Repeated:
    keep: TransactionView
    drop: TransactionView


def _known(fin: Finance, row: FinanceTransactionRow) -> Known:
    text = fin.open(DESCRIPTION, row.description)
    source = row.origin if row.origin in {MANUAL, BANK} else str(row.import_id)
    part = read_installment(text)
    return Known(
        row.id,
        row.account_id,
        row.posted_on,
        row.amount,
        source,
        normalize(text),
        (part.number, part.total) if part else None,
    )


def find_repeated(fin: Finance, month: YearMonth) -> list[Repeated]:
    """Os pares com pelo menos um lado no mês, fora de transferência e ainda não conferidos."""
    margin = timedelta(days=SAME_DAYS)
    first, last = month.first_day(), month.last_day()
    rows = {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=first - margin, end=last + margin)
        if row.transfer_id is None
    }
    money = currencies(fin)
    found = []
    for pair in repeated(_known(fin, row) for row in rows.values()):
        keep, drop = rows[pair.keep], rows[pair.drop]
        if keep.reconciled and drop.reconciled:
            continue
        if any(first <= row.posted_on <= last for row in (keep, drop)):
            found.append(
                Repeated(
                    view(fin, keep, money[keep.account_id]),
                    view(fin, drop, money[drop.account_id]),
                )
            )
    return found


def _pair(
    fin: Finance, keep_id: uuid.UUID, drop_id: uuid.UUID
) -> tuple[FinanceTransactionRow, FinanceTransactionRow]:
    """O par é achado de novo aqui: o que não é mais par é recusado."""
    fin.repo.lock_user(fin.user_id)
    keep = fin.repo.transaction(fin.user_id, keep_id)
    drop = fin.repo.transaction(fin.user_id, drop_id)
    if keep is None or drop is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    month = YearMonth.from_date(keep.posted_on)
    if not any(
        one.keep.id == keep_id and one.drop.id == drop_id for one in find_repeated(fin, month)
    ):
        raise FinanceConflictError(_CHANGED)
    return keep, drop


def drop_repeated(fin: Finance, keep_id: uuid.UUID, drop_id: uuid.UUID) -> None:
    keep, drop = _pair(fin, keep_id, drop_id)
    refuse_if_closed(fin, keep.posted_on)
    if (
        drop.own_share is not None
        or drop.id in fin.repo.linked_amounts(fin.user_id)
        or fin.repo.parts(fin.user_id, [drop.id])
        or fin.repo.attachments(fin.user_id, drop.id)
    ):
        raise FinanceConflictError(
            "O repetido tem devolução, divisão ou comprovante. Passe isso para o outro antes."
        )
    if drop.category_id is not None and (
        keep.category_id is None
        or (drop.category_source == MANUAL and keep.category_source != MANUAL)
    ):
        keep.category_id = drop.category_id
        keep.subcategory_id = drop.subcategory_id
        keep.category_source = drop.category_source
    keep.title = keep.title or drop.title
    keep.note = keep.note or drop.note
    if keep.reminder is None:
        keep.reminder, keep.reminder_on = drop.reminder, drop.reminder_on
    keep.related = keep.related or drop.related
    keep.paid_with = keep.paid_with or drop.paid_with
    if drop.tags:
        keep.tags = clean_tags([*(keep.tags or ()), *drop.tags])
    delete_transaction(fin, drop_id)


def keep_both(fin: Finance, keep_id: uuid.UUID, drop_id: uuid.UUID) -> None:
    for row in _pair(fin, keep_id, drop_id):
        row.reconciled = True
    fin.audit.record(fin.user_id, "finance.repeated_kept", "dois lançamentos iguais, conferidos")
