"""O IOF das compras no exterior junto da compra (`domain/finance/foreign_tax`), mês a mês.

O OK da pessoa dá ao IOF a categoria da compra e o nome "IOF de ...". "Não é" só o marca como
conferido. Quem já tem nome, categoria escolhida à mão ou conferência não é perguntado.
"""

import uuid
from dataclasses import dataclass
from datetime import timedelta

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceConflictError
from carteira.application.finance.transactions import (
    MAX_TITLE,
    TransactionView,
    currencies,
    refuse_if_closed,
    set_title,
    view,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.foreign_tax import MAX_DAYS, Charge, is_foreign_tax, pair_taxes
from carteira.domain.finance.text import normalize


@dataclass(frozen=True, slots=True)
class ForeignTax:
    tax: TransactionView
    purchase: TransactionView


def _asked(row: FinanceTransactionRow) -> bool:
    return not row.reconciled and row.title is None and row.category_source != "manual"


def foreign_taxes(fin: Finance, month: YearMonth) -> list[ForeignTax]:
    """Do mais novo ao mais antigo, com o IOF no mês."""
    first, last = month.first_day(), month.last_day()
    margin = timedelta(days=MAX_DAYS)
    rows = {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=first - margin, end=last + margin)
        if row.amount < 0 and row.transfer_id is None
    }
    charges = [
        Charge(
            row.id,
            row.account_id,
            row.posted_on,
            row.amount,
            normalize(fin.open(DESCRIPTION, row.description)),
        )
        for row in rows.values()
    ]
    if not any(is_foreign_tax(one.text) for one in charges):
        return []
    money = currencies(fin)
    found = []
    for tax_id, purchase_id in pair_taxes(charges).items():
        tax, purchase = rows[tax_id], rows[purchase_id]
        if first <= tax.posted_on <= last and _asked(tax):
            found.append(
                ForeignTax(
                    view(fin, tax, money[tax.account_id]),
                    view(fin, purchase, money[purchase.account_id]),
                )
            )
    found.sort(key=lambda one: (one.tax.posted_on, str(one.tax.id)), reverse=True)
    return found


def answer_foreign_tax(
    fin: Finance, month: YearMonth, tax_id: uuid.UUID, *, together: bool
) -> None:
    """O par é achado de novo aqui: o que mudou é recusado."""
    fin.repo.lock_user(fin.user_id)
    pair = next((one for one in foreign_taxes(fin, month) if one.tax.id == tax_id), None)
    row = fin.repo.transaction(fin.user_id, tax_id)
    if pair is None or row is None:
        raise FinanceConflictError("Este IOF mudou. Atualize a tela e confira.")
    if not together:
        row.reconciled = True
        fin.audit.record(fin.user_id, "finance.foreign_tax_kept", "IOF conferido")
        return
    refuse_if_closed(fin, row.posted_on)
    if pair.purchase.category_id is not None:
        row.category_id = pair.purchase.category_id
        row.subcategory_id = pair.purchase.subcategory_id
        row.category_source = "manual"
    name = pair.purchase.title or pair.purchase.description
    set_title(fin, tax_id, f"IOF de {' '.join(name.split())}"[:MAX_TITLE])
    fin.audit.record(fin.user_id, "finance.foreign_tax_joined", "IOF junto da compra")
