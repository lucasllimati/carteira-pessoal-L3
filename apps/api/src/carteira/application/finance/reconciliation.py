"""Conciliar: dizer o que é cada transação do mês, de qualquer conta ou cartão.

Uma entrada na conta é uma destas três coisas:

- **renda** (salário, pró-labore, lucros): recebe uma categoria de receita, a origem;
- **reembolso** de um gasto: liga-se ao gasto (`finance_reimbursements`), e os totais
  descontam o valor dos dois lados, no mês do gasto e no da entrada;
- **dinheiro da própria pessoa** que mudou de lugar (caixinha, `savings.py`): fora dos totais.

A saída é um gasto (com categoria), pode receber reembolsos ou foi guardada. Transferência entre
contas já está resolvida.

Os lançamentos continuam como vieram do banco; saldo da conta e projeção em caixa usam o
valor inteiro.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceReimbursementRow, FinanceTransactionRow
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.finance.savings import own_money_category
from carteira.application.finance.summary import CategoryTotal, category_totals
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import OWED_CATEGORY, REIMBURSED_CATEGORY, CategoryKind
from carteira.domain.finance.reimbursements import check_share, reimbursed_amount

MAX_REIMBURSEMENTS = 5000
# O reembolso chega depois da compra: os gastos oferecidos começam antes do mês e as entradas
# vão até depois dele.
WINDOW = timedelta(days=90)


@dataclass(frozen=True, slots=True)
class Reimbursement:
    id: uuid.UUID
    expense: TransactionView
    income: TransactionView
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Receivable:
    """Gasto dividido que ainda não voltou inteiro."""

    expense: TransactionView
    missing: Decimal


@dataclass(frozen=True, slots=True)
class Reconciliation:
    totals: list[CategoryTotal]  # receitas e gastos do mês, já descontados
    transactions: list[TransactionView]  # todas as do mês, de todas as contas e cartões
    pending: list[uuid.UUID]  # as do mês que ainda não dizem o que são
    expenses: list[TransactionView]  # gastos que ainda podem receber um reembolso
    incomes: list[TransactionView]  # entradas que ainda podem devolver um gasto
    reimbursements: list[Reimbursement]  # os que tocam o mês
    receivable: list[Receivable]  # de todos os meses, o que falta voltar


def _left(row: FinanceTransactionRow, linked: Mapping[uuid.UUID, Decimal]) -> Decimal:
    return abs(row.amount + linked.get(row.id, Decimal(0)))


def reconciliation(fin: Finance, month: YearMonth) -> Reconciliation:
    first, last = month.first_day(), month.last_day()
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    categories = fin.repo.categories(fin.user_id)
    neutral = {c.id for c in categories if c.is_neutral}
    # "Reembolsos" sem o gasto ligado ainda soma como receita: também espera conferência.
    undecided = {None} | {
        c.id
        for c in categories
        if c.name == REIMBURSED_CATEGORY and c.kind == CategoryKind.INCOME.value
    }
    rows = {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=first - WINDOW, end=last + WINDOW)
    }

    def shown(row: FinanceTransactionRow) -> TransactionView:
        return view(fin, row, money[row.account_id], linked)

    in_month = [row for row in rows.values() if first <= row.posted_on <= last]
    pending = [
        row.id
        for row in in_month
        if row.transfer_id is None
        and row.category_id in undecided
        and row.category_id not in neutral
        and _left(row, linked) > 0
    ]
    open_rows = [
        row
        for row in rows.values()
        if row.transfer_id is None and row.category_id not in neutral and _left(row, linked) > 0
    ]
    expenses = [shown(r) for r in open_rows if r.amount < 0 and r.posted_on <= last]
    incomes = [shown(r) for r in open_rows if r.amount > 0 and r.posted_on >= first]
    found = []
    for link in fin.repo.reimbursements(fin.user_id):
        if link.expense_id not in rows and link.income_id not in rows:
            continue
        expense = rows.get(link.expense_id) or fin.repo.transaction(fin.user_id, link.expense_id)
        income = rows.get(link.income_id) or fin.repo.transaction(fin.user_id, link.income_id)
        if expense is None or income is None:
            continue
        if first <= expense.posted_on <= last or first <= income.posted_on <= last:
            found.append(Reimbursement(link.id, shown(expense), shown(income), link.amount))
    return Reconciliation(
        category_totals(fin, month),
        [shown(row) for row in in_month],
        pending,
        expenses,
        incomes,
        found,
        [
            Receivable(shown(row), missing)
            for row in fin.repo.shared_expenses(fin.user_id)
            if (missing := _left(row, linked) - (row.own_share or Decimal(0))) > 0
        ],
    )


def _pick(fin: Finance, transaction_id: uuid.UUID) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    if row.transfer_id is not None:
        raise FinanceConflictError("Um dos lançamentos é de uma transferência: desfaça-a antes.")
    return row


def link_reimbursement(
    fin: Finance, expense_id: uuid.UUID, income_id: uuid.UUID, amount: Decimal | None
) -> uuid.UUID:
    """Liga uma entrada ao gasto que ela devolve. A mesma dupla duas vezes: recusa."""
    fin.repo.lock_user(fin.user_id)
    expense, income = _pick(fin, expense_id), _pick(fin, income_id)
    if expense.amount >= 0 or income.amount <= 0:
        raise FinanceConflictError("O reembolso liga uma entrada a um gasto.")
    money = currencies(fin)
    if money[expense.account_id] is not money[income.account_id]:
        raise FinanceConflictError("O gasto e o reembolso precisam ser da mesma moeda.")
    links = fin.repo.reimbursements(fin.user_id)
    if any(r.expense_id == expense_id and r.income_id == income_id for r in links):
        raise FinanceConflictError("Esses dois lançamentos já estão ligados.")
    require_room(len(links), 1, MAX_REIMBURSEMENTS)
    linked = fin.repo.linked_amounts(fin.user_id)
    row = fin.repo.add_reimbursement(
        FinanceReimbursementRow(
            user_id=fin.user_id,
            expense_id=expense_id,
            income_id=income_id,
            amount=reimbursed_amount(_left(expense, linked), _left(income, linked), amount),
        )
    )
    fin.audit.record(fin.user_id, "finance.reimbursement_linked", "reembolso ligado ao gasto")
    return row.id


def unlink_reimbursement(fin: Finance, reimbursement_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    if not fin.repo.delete_reimbursement(fin.user_id, reimbursement_id):
        raise FinanceNotFoundError("Reembolso não encontrado.")
    fin.audit.record(fin.user_id, "finance.reimbursement_unlinked", "reembolso desfeito")


def share_expense(fin: Finance, transaction_id: uuid.UUID, own_share: Decimal | None) -> None:
    """Dividi com alguém: só `own_share` conta como gasto, desde já. Nulo desfaz."""
    fin.repo.lock_user(fin.user_id)
    row = _pick(fin, transaction_id)
    if own_share is not None:
        if row.amount >= 0:
            raise FinanceConflictError("Só um gasto pode ser dividido.")
        check_share(-row.amount, own_share)
        if any(
            c.id == row.category_id and c.name == OWED_CATEGORY
            for c in fin.repo.categories(fin.user_id)
        ):
            raise FinanceConflictError(
                f'O gasto está em "{OWED_CATEGORY}", que já é todo de outra pessoa. '
                "Mude a categoria antes de dividir."
            )
    row.own_share = own_share
    fin.audit.record(fin.user_id, "finance.expense_shared", "divisão de um gasto")


def mark_own_money(fin: Finance, transaction_id: uuid.UUID) -> None:
    """É dinheiro da pessoa que mudou de lugar: fora dos totais, só este lançamento."""
    fin.repo.lock_user(fin.user_id)
    row = _pick(fin, transaction_id)
    category = own_money_category(fin, "in" if row.amount > 0 else "out")
    fin.repo.set_category(fin.user_id, [row.id], category, "manual")
    fin.audit.record(fin.user_id, "finance.savings_left_out", "caixinha fora dos totais")
