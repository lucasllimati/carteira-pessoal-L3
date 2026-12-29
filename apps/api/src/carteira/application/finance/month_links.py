"""Limpar os vínculos de um mês, para a pessoa refazer a conciliação.

Só o que liga um lançamento a outro: a devolução ao gasto, as duas pontas da transferência e a
compra ao dinheiro que a pagou (resgate da caixinha ou a entrada escolhida). A marca de
conferido sai só se a pessoa pedir. Nome, categoria, subcategoria, partes, etiquetas, anotação,
valores e quem deve ficam como estão.

Vale o vínculo com pelo menos um lado no mês: o outro lado pode ser do mês vizinho.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.categorize import unlink_groups
from carteira.application.finance.context import Finance
from carteira.domain.calendar import YearMonth

type LinkKind = Literal["refund", "transfer", "money", "checked"]


@dataclass(frozen=True, slots=True)
class MonthLinks:
    refunds: list[uuid.UUID]
    transfers: set[uuid.UUID]
    box_uses: list[tuple[uuid.UUID, uuid.UUID]]  # (resgate, compra)
    paid: list[uuid.UUID]  # compras com a entrada escolhida
    checked: list[FinanceTransactionRow]

    def counts(self) -> dict[LinkKind, int]:
        return {
            "refund": len(self.refunds),
            "transfer": len(self.transfers),
            "money": len(self.box_uses) + len(self.paid),
            "checked": len(self.checked),
        }


def month_links(fin: Finance, month: YearMonth) -> MonthLinks:
    rows = fin.repo.transactions(fin.user_id, start=month.first_day(), end=month.last_day())
    mine = {row.id for row in rows}
    # A compra separada da fatura não é uma devolução: desfazer aqui a contaria duas vezes.
    split = {line.id for line in fin.repo.split_lines(fin.user_id)}
    return MonthLinks(
        refunds=[
            link.id
            for link in fin.repo.reimbursements(fin.user_id)
            if (link.expense_id in mine or link.income_id in mine) and link.income_id not in split
        ],
        transfers={row.transfer_id for row in rows if row.transfer_id is not None},
        box_uses=[
            (use.withdrawal_id, use.expense_id)
            for use in fin.repo.box_uses(fin.user_id)
            if use.withdrawal_id in mine or use.expense_id in mine
        ],
        paid=[
            expense
            for expense, income in fin.repo.paid_by(fin.user_id)
            if expense in mine or income in mine
        ],
        checked=[row for row in rows if row.reconciled],
    )


def clear_month_links(fin: Finance, month: YearMonth, kinds: Collection[LinkKind]) -> int:
    """Tudo de uma vez, só os tipos pedidos. Quantos saíram."""
    fin.repo.lock_user(fin.user_id)
    found = month_links(fin, month)
    if "refund" in kinds:
        for link in found.refunds:
            fin.repo.delete_reimbursement(fin.user_id, link)
    if "transfer" in kinds:
        unlink_groups(fin, found.transfers)
    if "money" in kinds:
        _forget_money(fin, found)
    if "checked" in kinds:
        for row in found.checked:
            row.reconciled = False
    cleared = sum(count for kind, count in found.counts().items() if kind in kinds)
    if cleared:
        fin.audit.record(fin.user_id, "finance.links_cleared", f"{cleared} vínculos de {month}")
    return cleared


def _forget_money(fin: Finance, found: MonthLinks) -> None:
    gone = set(found.box_uses)
    kept: dict[uuid.UUID, list[uuid.UUID]] = {withdrawal: [] for withdrawal, _ in gone}
    for use in fin.repo.box_uses(fin.user_id):
        if use.withdrawal_id in kept and (use.withdrawal_id, use.expense_id) not in gone:
            kept[use.withdrawal_id].append(use.expense_id)
    for withdrawal, expenses in kept.items():
        fin.repo.set_box_uses(fin.user_id, withdrawal, expenses)
    for row in fin.repo.transactions_by_ids(fin.user_id, set(found.paid)):
        row.paid_by_id = None
