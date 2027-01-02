"""Finanças (ADR 0014): contas, categorias, importações, lançamentos e regras da pessoa.

Tudo por `user_id` (não por carteira de investimentos); recurso de outra pessoa = não
achou. Os campos cifrados chegam e saem cifrados: quem cifra e decifra é a aplicação,
com a chave da pessoa.
"""

import uuid
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import NamedTuple

from sqlalchemy import (
    ColumnElement,
    Date,
    Subquery,
    and_,
    case,
    cast,
    delete,
    exists,
    func,
    or_,
    select,
    true,
    union_all,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, SessionTransaction, undefer

from carteira.adapters.persistence.db import Base
from carteira.adapters.persistence.models import (
    FinanceAccountRow,
    FinanceAttachmentRow,
    FinanceBalanceCheckRow,
    FinanceBankAccessRow,
    FinanceBankBoxRow,
    FinanceBankLinkRow,
    FinanceBoxUseRow,
    FinanceBudgetGroupMemberRow,
    FinanceBudgetGroupRow,
    FinanceBudgetRow,
    FinanceCategoryRow,
    FinanceClosedMonthRow,
    FinanceEntryChangeRow,
    FinanceForecastRow,
    FinanceImportRow,
    FinanceIncomeCreditRow,
    FinanceInvoiceCheckRow,
    FinanceLoanRow,
    FinancePayableRow,
    FinanceReceivableRow,
    FinanceRecurringMonthRow,
    FinanceRecurringRow,
    FinanceReimbursementRow,
    FinanceRewardRow,
    FinanceRuleRow,
    FinanceSplitRuleRow,
    FinanceSubcategoryRow,
    FinanceTagLimitRow,
    FinanceTransactionPartRow,
    FinanceTransactionRow,
    FinanceWarrantyRow,
)
from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.adapters.persistence.trash import keep_deleted
from carteira.domain.finance.coverage import ImportedMonth
from carteira.domain.finance.matching import CHANGE_LIMIT, CHANGE_SHARE

_BATCH = 1000


@dataclass(frozen=True, slots=True)
class NewTransaction:
    """Linha a gravar (descrição já cifrada; a chave sai da conta e dos campos)."""

    account_id: uuid.UUID
    posted_on: date
    amount: Decimal
    description: bytes
    dedupe_key: str
    origin: str
    category_id: uuid.UUID | None = None
    category_source: str | None = None
    note: bytes | None = None
    subcategory_id: uuid.UUID | None = None
    title: bytes | None = None
    tags: tuple[str, ...] = ()
    reconciled: bool = False


@dataclass(frozen=True, slots=True)
class DayFlowSum:
    """Soma de um grupo (dia, conta, categoria, sinal); o sinal do total é o do grupo."""

    day: date
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    total: Decimal


@dataclass(frozen=True, slots=True)
class MonthFlowSum:
    """Soma de um grupo (mês, conta, categoria, sinal); o sinal do total é o do grupo."""

    year: int
    month: int
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    total: Decimal


def _counts_in_totals(
    user_id: uuid.UUID, category: ColumnElement[uuid.UUID | None]
) -> ColumnElement[bool]:
    """Sem categoria ou de categoria que entra nos totais (não neutra)."""
    neutral = select(FinanceCategoryRow.id).where(
        FinanceCategoryRow.user_id == user_id, FinanceCategoryRow.is_neutral
    )
    return or_(category.is_(None), category.not_in(neutral))


def _linked(user_id: uuid.UUID) -> Subquery:
    """Quanto os reembolsos ligados mudam cada lançamento: o gasto encolhe (soma), a entrada
    também (subtrai), junto com o que alguém adiantou nela."""
    link, credit = FinanceReimbursementRow, FinanceIncomeCreditRow
    sides = union_all(
        select(link.expense_id.label("id"), link.amount.label("delta")).where(
            link.user_id == user_id
        ),
        select(link.income_id, -link.amount).where(link.user_id == user_id),
        select(credit.income_id, -credit.amount).where(credit.user_id == user_id),
    ).subquery()
    return (
        select(sides.c.id, func.sum(sides.c.delta).label("delta")).group_by(sides.c.id).subquery()
    )


def _own(linked: Subquery) -> ColumnElement[Decimal]:
    """O valor que é da pessoa: o do banco menos o que foi devolvido ou, no gasto dividido, o
    que ainda vão devolver (o maior dos dois)."""
    row = FinanceTransactionRow
    returned = func.coalesce(linked.c.delta, 0)
    return row.amount + case(
        (row.own_share.is_not(None), func.greatest(returned, -row.amount - row.own_share)),
        else_=returned,
    )


def _flows(user_id: uuid.UUID, start: date, end: date, *, cash: bool = False) -> Subquery:
    """O dinheiro de cada lançamento por categoria, fora de transferência: uma linha por
    parte (`finance_transaction_parts`) e uma com o resto, na categoria do lançamento. Se só
    uma fração do valor é da pessoa (dividido, devolvido), cada parte encolhe na mesma
    proporção, e o centavo do arredondamento fica no resto: a soma é sempre a do lançamento.

    `cash`: vale o que o banco mexeu, não a parte da pessoa."""
    row, part, linked = FinanceTransactionRow, FinanceTransactionPartRow, _linked(user_id)
    base = (
        select(
            row.id,
            row.account_id,
            row.posted_on,
            row.category_id,
            row.subcategory_id,
            row.is_fixed,
            row.reconciled,
            row.amount,
            (row.amount if cash else _own(linked)).label("value"),
        )
        .outerjoin(linked, linked.c.id == row.id)
        .where(
            row.user_id == user_id,
            row.transfer_id.is_(None),
            row.posted_on >= start,
            row.posted_on <= end,
        )
        .cte("base")
    )
    cut = (
        select(
            base.c.id,
            part.category_id,
            part.subcategory_id,
            func.round(part.amount * base.c.value / func.abs(base.c.amount), 2).label("value"),
        )
        .join(base, base.c.id == part.transaction_id)
        .where(part.user_id == user_id)
        .cte("cut")
    )
    taken = select(cut.c.id, func.sum(cut.c.value).label("value")).group_by(cut.c.id).subquery()
    same = (base.c.account_id, base.c.posted_on, base.c.is_fixed, base.c.reconciled)
    return union_all(
        select(
            base.c.id,
            *same,
            base.c.category_id,
            base.c.subcategory_id,
            (base.c.amount < 0).label("outgoing"),
            (base.c.value - func.coalesce(taken.c.value, 0)).label("value"),
        ).outerjoin(taken, taken.c.id == base.c.id),
        select(
            base.c.id,
            *same,
            cut.c.category_id,
            cut.c.subcategory_id,
            (base.c.amount < 0).label("outgoing"),
            cut.c.value,
        ).join(base, base.c.id == cut.c.id),
    ).subquery("flows")


class SplitLine(NamedTuple):
    """A linha que compensa uma compra separada de um pagamento de fatura."""

    id: uuid.UUID
    purchase_id: uuid.UUID
    payment_id: uuid.UUID
    amount: Decimal


class PostedEntry(NamedTuple):
    """Um lançamento que um recorrente criou: a descrição continua cifrada."""

    id: uuid.UUID
    posted_on: date
    amount: Decimal
    description: bytes
    origin: str = "manual"


class FlowLine(NamedTuple):
    """Uma parte de um lançamento, com sinal e sem as colunas cifradas."""

    id: uuid.UUID
    account_id: uuid.UUID
    category_id: uuid.UUID | None
    posted_on: date
    value: Decimal


class CategorizedSpending(NamedTuple):
    """Uma saída com categoria, sem as colunas cifradas."""

    id: uuid.UUID
    account_id: uuid.UUID
    category_id: uuid.UUID
    posted_on: date
    amount: Decimal
    reconciled: bool


class FinanceRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def savepoint(self) -> SessionTransaction:
        """Ponto de retorno dentro do pedido (`with`): um erro desfaz só o bloco."""
        return self._session.begin_nested()

    def keep_deleted(self, user_id: uuid.UUID, rows: Sequence[Base]) -> None:
        """Guarda na lixeira o lançamento que vai ser apagado (30 dias)."""
        keep_deleted(self._session, user_id, None, "transaction", rows)

    def lock_user(self, user_id: uuid.UUID) -> None:
        """O mesmo advisory lock das importações de investimentos: uma mudança por vez."""
        LedgerRepository(self._session, None).lock_user(user_id)

    # --- Contas -------------------------------------------------------------------

    def accounts(self, user_id: uuid.UUID) -> Sequence[FinanceAccountRow]:
        return self._session.scalars(
            select(FinanceAccountRow)
            .where(FinanceAccountRow.user_id == user_id)
            .order_by(FinanceAccountRow.is_archived, FinanceAccountRow.name)
        ).all()

    def account(self, user_id: uuid.UUID, account_id: uuid.UUID) -> FinanceAccountRow | None:
        return self._session.scalar(
            select(FinanceAccountRow).where(
                FinanceAccountRow.user_id == user_id, FinanceAccountRow.id == account_id
            )
        )

    def account_by_mac(self, user_id: uuid.UUID, mac: str) -> FinanceAccountRow | None:
        return self._session.scalar(
            select(FinanceAccountRow).where(
                FinanceAccountRow.user_id == user_id, FinanceAccountRow.number_mac == mac
            )
        )

    def add_account(self, row: FinanceAccountRow) -> FinanceAccountRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_account(self, user_id: uuid.UUID, account_id: uuid.UUID) -> bool:
        """Apaga a conta com os lançamentos, importações e regras dela (cascade)."""
        found = self._session.scalar(
            delete(FinanceAccountRow)
            .where(FinanceAccountRow.user_id == user_id, FinanceAccountRow.id == account_id)
            .returning(FinanceAccountRow.id)
        )
        return found is not None

    def count_accounts(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceAccountRow, user_id)

    def account_totals(self, user_id: uuid.UUID) -> dict[uuid.UUID, tuple[Decimal, int]]:
        """Por conta: soma dos lançamentos e quantos há. Em conta corrente só valem os desde a
        data do saldo inicial; no cartão vale tudo (o saldo inicial é só a dívida de fora)."""
        moved = case(
            (
                (FinanceAccountRow.kind == "credit_card")
                | (FinanceTransactionRow.posted_on >= FinanceAccountRow.opening_date),
                FinanceTransactionRow.amount,
            ),
            else_=0,
        )
        rows = self._session.execute(
            select(
                FinanceTransactionRow.account_id,
                func.coalesce(func.sum(moved), 0).label("total"),
                func.count().label("entries"),
            )
            .join(
                FinanceAccountRow,
                and_(
                    FinanceAccountRow.user_id == FinanceTransactionRow.user_id,
                    FinanceAccountRow.id == FinanceTransactionRow.account_id,
                ),
            )
            .where(FinanceTransactionRow.user_id == user_id)
            .group_by(FinanceTransactionRow.account_id)
        )
        return {row.account_id: (Decimal(row.total), row.entries) for row in rows}

    def account_origins(self, user_id: uuid.UUID) -> dict[uuid.UUID, set[str]]:
        """De onde vieram os lançamentos de cada conta."""
        row = FinanceTransactionRow
        found: dict[uuid.UUID, set[str]] = {}
        for account_id, origin in self._session.execute(
            select(row.account_id, row.origin).where(row.user_id == user_id).distinct()
        ):
            found.setdefault(account_id, set()).add(origin)
        return found

    def has_transactions(self, user_id: uuid.UUID, account_id: uuid.UUID) -> bool:
        return bool(
            self._session.scalar(
                select(
                    exists().where(
                        FinanceTransactionRow.user_id == user_id,
                        FinanceTransactionRow.account_id == account_id,
                    )
                )
            )
        )

    # --- Categorias ---------------------------------------------------------------

    def categories(self, user_id: uuid.UUID) -> Sequence[FinanceCategoryRow]:
        return self._session.scalars(
            select(FinanceCategoryRow)
            .where(FinanceCategoryRow.user_id == user_id)
            .order_by(FinanceCategoryRow.kind, FinanceCategoryRow.name)
        ).all()

    def category(self, user_id: uuid.UUID, category_id: uuid.UUID) -> FinanceCategoryRow | None:
        return self._session.scalar(
            select(FinanceCategoryRow).where(
                FinanceCategoryRow.user_id == user_id, FinanceCategoryRow.id == category_id
            )
        )

    def add_categories(self, user_id: uuid.UUID, items: Iterable[tuple[str, str]]) -> None:
        """(tipo, nome); o que já existe fica (as padrão entram uma vez só)."""
        values = [{"user_id": user_id, "kind": kind, "name": name} for kind, name in items]
        if values:
            self._session.execute(
                insert(FinanceCategoryRow)
                .values(values)
                .on_conflict_do_nothing(index_elements=["user_id", "kind", "name"])
            )

    def count_categories(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceCategoryRow, user_id)

    def move_category(
        self, user_id: uuid.UUID, category_id: uuid.UUID, target_id: uuid.UUID
    ) -> None:
        """Lançamentos, regras, previsões e recorrentes de uma categoria passam para outra
        (antes de apagá-la)."""
        for owner in (FinanceTransactionRow, FinanceTransactionPartRow, FinanceRuleRow):
            self._session.execute(
                update(owner)
                .where(owner.user_id == user_id, owner.category_id == category_id)
                .values(category_id=target_id, subcategory_id=None)
            )
        for table in (FinanceForecastRow, FinanceRecurringRow):
            self._session.execute(
                update(table)
                .where(table.user_id == user_id, table.category_id == category_id)
                .values(category_id=target_id)
            )

    def delete_category(self, user_id: uuid.UUID, category_id: uuid.UUID) -> None:
        self._session.execute(
            delete(FinanceCategoryRow).where(
                FinanceCategoryRow.user_id == user_id, FinanceCategoryRow.id == category_id
            )
        )

    # --- Subcategorias e partes de um lançamento -----------------------------------

    def subcategories(self, user_id: uuid.UUID) -> Sequence[FinanceSubcategoryRow]:
        row = FinanceSubcategoryRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.name, row.id)
        ).all()

    def add_subcategory(self, row: FinanceSubcategoryRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_subcategory(self, row: FinanceSubcategoryRow) -> None:
        """Os lançamentos e as regras ficam só com a categoria."""
        for owner in (FinanceTransactionRow, FinanceTransactionPartRow, FinanceRuleRow):
            self._session.execute(
                update(owner)
                .where(owner.user_id == row.user_id, owner.subcategory_id == row.id)
                .values(subcategory_id=None)
            )
        self._session.delete(row)
        self._session.flush()

    def parts(
        self, user_id: uuid.UUID, ids: Collection[uuid.UUID] | None = None
    ) -> dict[uuid.UUID, list[FinanceTransactionPartRow]]:
        """As partes de cada lançamento, da maior para a menor."""
        row = FinanceTransactionPartRow
        query = select(row).where(row.user_id == user_id)
        if ids is not None:
            query = query.where(row.transaction_id.in_(list(ids)))
        found: dict[uuid.UUID, list[FinanceTransactionPartRow]] = {}
        for item in self._session.scalars(query.order_by(row.amount.desc(), row.id)):
            found.setdefault(item.transaction_id, []).append(item)
        return found

    def set_parts(
        self,
        user_id: uuid.UUID,
        transaction_id: uuid.UUID,
        parts: Sequence[tuple[uuid.UUID, uuid.UUID | None, Decimal]],
    ) -> None:
        row = FinanceTransactionPartRow
        self._session.execute(
            delete(row).where(row.user_id == user_id, row.transaction_id == transaction_id)
        )
        for category_id, subcategory_id, amount in parts:
            self._session.add(
                row(
                    user_id=user_id,
                    transaction_id=transaction_id,
                    category_id=category_id,
                    subcategory_id=subcategory_id,
                    amount=amount,
                )
            )
            self._session.flush()

    def category_values(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> list[tuple[uuid.UUID, uuid.UUID | None, Decimal]]:
        """(conta, categoria, valor da pessoa) de cada lançamento, já separado em partes."""
        flow = _flows(user_id, start, end).c
        found = self._session.execute(
            select(flow.account_id, flow.category_id, flow.value).where(flow.value != 0)
        ).all()
        return [(account, category, Decimal(value)) for account, category, value in found]

    def flow_lines(
        self, user_id: uuid.UUID, accounts: Collection[uuid.UUID], *, start: date, end: date
    ) -> list[FlowLine]:
        """Um a um, já separados em partes e com o valor da pessoa; também os fora dos totais."""
        flow = _flows(user_id, start, end).c
        found = self._session.execute(
            select(flow.id, flow.account_id, flow.category_id, flow.posted_on, flow.value).where(
                flow.value != 0, flow.account_id.in_(list(accounts))
            )
        ).all()
        return [
            FlowLine(key, account, category, day, Decimal(value))
            for key, account, category, day, value in found
        ]

    def paid_by(self, user_id: uuid.UUID) -> list[tuple[uuid.UUID, uuid.UUID]]:
        """(gasto, entrada que a pessoa escolheu para ele)."""
        row = FinanceTransactionRow
        found = self._session.execute(
            select(row.id, row.paid_by_id)
            .where(row.user_id == user_id, row.paid_by_id.is_not(None))
            .order_by(row.posted_on, row.id)
        ).all()
        return [(key, income) for key, income in found if income is not None]

    def split_lines(self, user_id: uuid.UUID) -> list[SplitLine]:
        row = FinanceTransactionRow
        found = self._session.execute(
            select(row.id, row.split_purchase_id, row.split_payment_id, row.amount)
            .where(row.user_id == user_id, row.split_purchase_id.is_not(None))
            .order_by(row.posted_on, row.id)
        ).all()
        return [
            SplitLine(key, purchase, payment, amount)
            for key, purchase, payment, amount in found
            if purchase is not None and payment is not None
        ]

    def chosen_invoices(self, user_id: uuid.UUID) -> dict[uuid.UUID, date]:
        """Compra no cartão -> mês da fatura que a pessoa escolheu."""
        row = FinanceTransactionRow
        found = self._session.execute(
            select(row.id, row.invoice_month)
            .where(row.user_id == user_id, row.invoice_month.is_not(None))
            .order_by(row.posted_on, row.id)
        ).all()
        return {key: month for key, month in found if month is not None}

    def expense_details(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> list[tuple[uuid.UUID, uuid.UUID | None, uuid.UUID | None, Decimal]]:
        """(conta, categoria, subcategoria, soma) por sinal, só do que entra nos totais."""
        flow = _flows(user_id, start, end).c
        groups = (flow.account_id, flow.category_id, flow.subcategory_id, flow.outgoing)
        rows = self._session.execute(
            select(*groups, func.sum(flow.value))
            .where(_counts_in_totals(user_id, flow.category_id), flow.value != 0)
            .group_by(*groups)
        ).all()
        return [
            (account, category, sub, Decimal(total)) for account, category, sub, _, total in rows
        ]

    # --- Orçamentos (F3) ----------------------------------------------------------

    def budgets(self, user_id: uuid.UUID) -> Sequence[FinanceBudgetRow]:
        return self._session.scalars(
            select(FinanceBudgetRow)
            .where(FinanceBudgetRow.user_id == user_id)
            .order_by(FinanceBudgetRow.category_id, FinanceBudgetRow.month.nulls_first())
        ).all()

    def count_budgets(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceBudgetRow, user_id)

    def budget(
        self, user_id: uuid.UUID, category_id: uuid.UUID, month: date | None
    ) -> FinanceBudgetRow | None:
        return self._session.scalar(
            select(FinanceBudgetRow).where(
                FinanceBudgetRow.user_id == user_id,
                FinanceBudgetRow.category_id == category_id,
                FinanceBudgetRow.month.is_(None)
                if month is None
                else FinanceBudgetRow.month == month,
            )
        )

    def add_budget(self, row: FinanceBudgetRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_budget(self, row: FinanceBudgetRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Grupos do orçamento por % da receita -------------------------------------

    def budget_groups(self, user_id: uuid.UUID) -> Sequence[FinanceBudgetGroupRow]:
        return self._session.scalars(
            select(FinanceBudgetGroupRow)
            .where(FinanceBudgetGroupRow.user_id == user_id)
            .order_by(FinanceBudgetGroupRow.percent.desc(), FinanceBudgetGroupRow.name)
        ).all()

    def budget_group(self, user_id: uuid.UUID, group_id: uuid.UUID) -> FinanceBudgetGroupRow | None:
        return self._session.scalar(
            select(FinanceBudgetGroupRow).where(
                FinanceBudgetGroupRow.user_id == user_id, FinanceBudgetGroupRow.id == group_id
            )
        )

    def count_budget_groups(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceBudgetGroupRow, user_id)

    def add_budget_group(self, row: FinanceBudgetGroupRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_budget_group(self, row: FinanceBudgetGroupRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def group_members(self, user_id: uuid.UUID) -> dict[uuid.UUID, uuid.UUID]:
        """Categoria → grupo, da pessoa."""
        rows = self._session.execute(
            select(
                FinanceBudgetGroupMemberRow.category_id, FinanceBudgetGroupMemberRow.group_id
            ).where(FinanceBudgetGroupMemberRow.user_id == user_id)
        ).all()
        return {row.category_id: row.group_id for row in rows}

    def set_group_members(
        self, user_id: uuid.UUID, group_id: uuid.UUID, category_ids: Collection[uuid.UUID]
    ) -> None:
        """O grupo passa a ter exatamente essas categorias; uma categoria que estava em
        outro grupo da pessoa muda para este."""
        self._session.execute(
            delete(FinanceBudgetGroupMemberRow).where(
                FinanceBudgetGroupMemberRow.user_id == user_id,
                or_(
                    FinanceBudgetGroupMemberRow.group_id == group_id,
                    FinanceBudgetGroupMemberRow.category_id.in_(list(category_ids)),
                ),
            )
        )
        self._session.add_all(
            FinanceBudgetGroupMemberRow(user_id=user_id, group_id=group_id, category_id=c)
            for c in category_ids
        )
        self._session.flush()

    # --- Previsões (F3b) -----------------------------------------------------------

    def forecasts(self, user_id: uuid.UUID) -> Sequence[FinanceForecastRow]:
        return self._session.scalars(
            select(FinanceForecastRow)
            .where(FinanceForecastRow.user_id == user_id)
            .order_by(FinanceForecastRow.start_month, FinanceForecastRow.created_at)
        ).all()

    def count_forecasts(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceForecastRow, user_id)

    def forecast(self, user_id: uuid.UUID, forecast_id: uuid.UUID) -> FinanceForecastRow | None:
        return self._session.scalar(
            select(FinanceForecastRow).where(
                FinanceForecastRow.user_id == user_id, FinanceForecastRow.id == forecast_id
            )
        )

    def add_forecast(self, row: FinanceForecastRow) -> FinanceForecastRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_forecast(self, row: FinanceForecastRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Dívidas -------------------------------------------------------------------

    def loans(self, user_id: uuid.UUID) -> Sequence[FinanceLoanRow]:
        return self._session.scalars(
            select(FinanceLoanRow)
            .where(FinanceLoanRow.user_id == user_id)
            .order_by(FinanceLoanRow.created_at, FinanceLoanRow.id)
        ).all()

    def count_loans(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceLoanRow, user_id)

    def loan(self, user_id: uuid.UUID, loan_id: uuid.UUID) -> FinanceLoanRow | None:
        return self._session.scalar(
            select(FinanceLoanRow).where(
                FinanceLoanRow.user_id == user_id, FinanceLoanRow.id == loan_id
            )
        )

    def add_loan(self, row: FinanceLoanRow) -> FinanceLoanRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_loan(self, row: FinanceLoanRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Cashback, pontos e milhas -------------------------------------------------

    def rewards(self, user_id: uuid.UUID) -> Sequence[FinanceRewardRow]:
        return self._session.scalars(
            select(FinanceRewardRow)
            .where(FinanceRewardRow.user_id == user_id)
            .order_by(FinanceRewardRow.created_at, FinanceRewardRow.id)
        ).all()

    def count_rewards(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceRewardRow, user_id)

    def reward(self, user_id: uuid.UUID, reward_id: uuid.UUID) -> FinanceRewardRow | None:
        return self._session.scalar(
            select(FinanceRewardRow).where(
                FinanceRewardRow.user_id == user_id, FinanceRewardRow.id == reward_id
            )
        )

    def add_reward(self, row: FinanceRewardRow) -> FinanceRewardRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_reward(self, row: FinanceRewardRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Garantias -----------------------------------------------------------------

    def warranties(self, user_id: uuid.UUID) -> Sequence[FinanceWarrantyRow]:
        """Sem o arquivo; a que acaba primeiro em cima."""
        return self._session.scalars(
            select(FinanceWarrantyRow)
            .where(FinanceWarrantyRow.user_id == user_id)
            .order_by(FinanceWarrantyRow.ends_on, FinanceWarrantyRow.id)
        ).all()

    def count_warranties(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceWarrantyRow, user_id)

    def warranty(
        self, user_id: uuid.UUID, warranty_id: uuid.UUID, *, with_content: bool = False
    ) -> FinanceWarrantyRow | None:
        query = select(FinanceWarrantyRow).where(
            FinanceWarrantyRow.user_id == user_id, FinanceWarrantyRow.id == warranty_id
        )
        if with_content:
            query = query.options(undefer(FinanceWarrantyRow.content))
        return self._session.scalar(query)

    def add_warranty(self, row: FinanceWarrantyRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_warranty(self, row: FinanceWarrantyRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Lançamentos recorrentes ---------------------------------------------------

    def recurring(self, user_id: uuid.UUID) -> Sequence[FinanceRecurringRow]:
        return self._session.scalars(
            select(FinanceRecurringRow)
            .where(FinanceRecurringRow.user_id == user_id)
            .order_by(FinanceRecurringRow.day_of_month, FinanceRecurringRow.created_at)
        ).all()

    def count_recurring(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceRecurringRow, user_id)

    def recurring_row(
        self, user_id: uuid.UUID, recurring_id: uuid.UUID
    ) -> FinanceRecurringRow | None:
        return self._session.scalar(
            select(FinanceRecurringRow).where(
                FinanceRecurringRow.user_id == user_id, FinanceRecurringRow.id == recurring_id
            )
        )

    def add_recurring(self, row: FinanceRecurringRow) -> FinanceRecurringRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_recurring(self, row: FinanceRecurringRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def recurring_months(
        self, user_id: uuid.UUID, month: date
    ) -> Sequence[FinanceRecurringMonthRow]:
        return self._session.scalars(
            select(FinanceRecurringMonthRow).where(
                FinanceRecurringMonthRow.user_id == user_id,
                FinanceRecurringMonthRow.month == month,
            )
        ).all()

    def skipped_recurring_months(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> set[tuple[uuid.UUID, date]]:
        """(modelo, primeiro dia do mês) dos meses que a pessoa pulou entre `start` e `end`."""
        mark = FinanceRecurringMonthRow
        found = self._session.execute(
            select(mark.recurring_id, mark.month).where(
                mark.user_id == user_id,
                mark.month >= start,
                mark.month <= end,
                mark.status == "skipped",
            )
        ).all()
        return {(r.recurring_id, r.month) for r in found}

    def last_movement(
        self, user_id: uuid.UUID, account_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, date]:
        """O dia do último lançamento de cada conta, até onde o extrato dela já chegou."""
        row = FinanceTransactionRow
        found = self._session.execute(
            select(row.account_id, func.max(row.posted_on))
            .where(row.user_id == user_id, row.account_id.in_(list(account_ids)))
            .group_by(row.account_id)
        ).all()
        return dict(found)

    def month_amounts(
        self,
        user_id: uuid.UUID,
        *,
        start: date,
        end: date,
        account_ids: Collection[uuid.UUID],
    ) -> list[tuple[uuid.UUID, uuid.UUID, Decimal, date, bytes]]:
        """(id, conta, valor, dia, descrição cifrada) dos lançamentos fora de transferência no
        intervalo e nessas contas, sem montar a linha inteira."""
        row = FinanceTransactionRow
        found = self._session.execute(
            select(row.id, row.account_id, row.amount, row.posted_on, row.description).where(
                row.user_id == user_id,
                row.posted_on >= start,
                row.posted_on <= end,
                row.transfer_id.is_(None),
                row.account_id.in_(list(account_ids)),
            )
        ).all()
        return [(r.id, r.account_id, r.amount, r.posted_on, r.description) for r in found]

    def posted_amounts(
        self,
        user_id: uuid.UUID,
        recurring_ids: Collection[uuid.UUID],
        *,
        since: date,
        before: date,
    ) -> dict[uuid.UUID, list[Decimal]]:
        """O valor dos lançamentos que cada recorrente criou (mês `posted`) nos meses de `since`
        até antes de `before`, do mais recente ao mais antigo (empate: pelo id), sem ler as
        colunas cifradas. Limitado pela janela: no máximo um por modelo e mês."""
        tx = FinanceTransactionRow
        mark = FinanceRecurringMonthRow
        found = self._session.execute(
            select(mark.recurring_id, tx.amount)
            .join(tx, (tx.user_id == mark.user_id) & (tx.id == mark.transaction_id))
            .where(
                mark.user_id == user_id,
                mark.recurring_id.in_(list(recurring_ids)),
                mark.status == "posted",
                mark.month >= since,
                mark.month < before,
            )
            .order_by(mark.month.desc(), tx.id)
        ).all()
        amounts: dict[uuid.UUID, list[Decimal]] = {}
        for row in found:
            amounts.setdefault(row.recurring_id, []).append(row.amount)
        return amounts

    def posted_by_recurring(
        self, user_id: uuid.UUID, account_id: uuid.UUID, *, start: date, end: date
    ) -> list[PostedEntry]:
        """Os lançamentos que um recorrente criou (o mês está `posted` e ligado a eles) nessa
        conta e nesse intervalo, em ordem fixa (data, id): o desempate do pareamento usa a
        posição, e a prévia e a importação têm de escolher os mesmos pares."""
        tx = FinanceTransactionRow
        mark = FinanceRecurringMonthRow
        found = self._session.execute(
            select(tx.id, tx.posted_on, tx.amount, tx.description)
            .join(mark, (mark.user_id == tx.user_id) & (mark.transaction_id == tx.id))
            .where(
                tx.user_id == user_id,
                tx.account_id == account_id,
                tx.posted_on >= start,
                tx.posted_on <= end,
                mark.status == "posted",
            )
            .order_by(tx.posted_on, tx.id)
        ).all()
        return [PostedEntry(r.id, r.posted_on, r.amount, r.description) for r in found]

    def typed_entries(
        self,
        user_id: uuid.UUID,
        account_id: uuid.UUID,
        *,
        start: date,
        end: date,
        origins: Collection[str] = (),
        not_keys: Collection[str] = (),
    ) -> list[PostedEntry]:
        """Os lançamentos à mão da conta no intervalo que não vieram de um recorrente (esses
        têm o casamento próprio, com valor até 10% diferente). `origins`: também os que vieram
        assim, menos os das chaves `not_keys` (já são linhas do arquivo)."""
        tx, mark = FinanceTransactionRow, FinanceRecurringMonthRow
        found = self._session.execute(
            select(tx.id, tx.posted_on, tx.amount, tx.description, tx.origin, tx.dedupe_key)
            .where(
                tx.user_id == user_id,
                tx.account_id == account_id,
                tx.posted_on >= start,
                tx.posted_on <= end,
                or_(
                    and_(tx.origin == "manual", tx.transfer_id.is_(None)),
                    tx.origin.in_(list(origins)),
                ),
                ~exists().where(mark.user_id == tx.user_id, mark.transaction_id == tx.id),
            )
            .order_by(tx.posted_on, tx.id)
        ).all()
        taken = set(not_keys)
        return [
            PostedEntry(r.id, r.posted_on, r.amount, r.description, r.origin)
            for r in found
            if r.dedupe_key not in taken
        ]

    def statement_lines(
        self, user_id: uuid.UUID, account_id: uuid.UUID, *, start: date, end: date
    ) -> list[tuple[date, Decimal]]:
        """(data, valor) do que veio de extrato ou planilha (não é à mão) nessa conta e
        nesse intervalo, sem ler as colunas cifradas."""
        row = FinanceTransactionRow
        found = self._session.execute(
            select(row.posted_on, row.amount).where(
                row.user_id == user_id,
                row.account_id == account_id,
                row.posted_on >= start,
                row.posted_on <= end,
                row.origin != "manual",
            )
        ).all()
        return [(r.posted_on, r.amount) for r in found]

    def all_recurring_months(self, user_id: uuid.UUID) -> Sequence[FinanceRecurringMonthRow]:
        return self._session.scalars(
            select(FinanceRecurringMonthRow)
            .where(FinanceRecurringMonthRow.user_id == user_id)
            .order_by(FinanceRecurringMonthRow.month, FinanceRecurringMonthRow.created_at)
        ).all()

    def recurring_month(
        self, user_id: uuid.UUID, recurring_id: uuid.UUID, month: date
    ) -> FinanceRecurringMonthRow | None:
        return self._session.scalar(
            select(FinanceRecurringMonthRow).where(
                FinanceRecurringMonthRow.user_id == user_id,
                FinanceRecurringMonthRow.recurring_id == recurring_id,
                FinanceRecurringMonthRow.month == month,
            )
        )

    def add_recurring_month(self, row: FinanceRecurringMonthRow) -> FinanceRecurringMonthRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_recurring_month(self, row: FinanceRecurringMonthRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Importações --------------------------------------------------------------

    def import_by_hash(
        self, user_id: uuid.UUID, account_id: uuid.UUID, sha256: str
    ) -> FinanceImportRow | None:
        return self._session.scalar(
            select(FinanceImportRow).where(
                FinanceImportRow.user_id == user_id,
                FinanceImportRow.account_id == account_id,
                FinanceImportRow.file_sha256 == sha256,
            )
        )

    def add_import(self, row: FinanceImportRow) -> FinanceImportRow:
        self._session.add(row)
        self._session.flush()
        return row

    def imports(self, user_id: uuid.UUID) -> Sequence[FinanceImportRow]:
        return self._session.scalars(
            select(FinanceImportRow)
            .where(FinanceImportRow.user_id == user_id)
            .order_by(FinanceImportRow.created_at.desc())
        ).all()

    def delete_import(self, user_id: uuid.UUID, import_id: uuid.UUID) -> bool:
        """Desfaz a importação: os lançamentos dela saem junto (cascade)."""
        found = self._session.scalar(
            delete(FinanceImportRow)
            .where(FinanceImportRow.user_id == user_id, FinanceImportRow.id == import_id)
            .returning(FinanceImportRow.id)
        )
        return found is not None

    # --- Open Finance -------------------------------------------------------------

    def bank_access(self, user_id: uuid.UUID) -> FinanceBankAccessRow | None:
        return self._session.get(FinanceBankAccessRow, user_id, populate_existing=True)

    def bank_links(self, user_id: uuid.UUID) -> Sequence[FinanceBankLinkRow]:
        row = FinanceBankLinkRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.created_at, row.id)
        ).all()

    def bank_boxes(self, user_id: uuid.UUID) -> Sequence[FinanceBankBoxRow]:
        """O total das caixinhas no banco, da maior taxa para a menor."""
        row = FinanceBankBoxRow
        return self._session.scalars(
            select(row)
            .where(row.user_id == user_id)
            .order_by(row.cdi_pct.desc().nulls_last(), row.id)
        ).all()

    def set_bank_boxes(self, user_id: uuid.UUID, rows: Iterable[FinanceBankBoxRow]) -> None:
        """Troca os totais pelos desta leitura."""
        self._session.execute(delete(FinanceBankBoxRow).where(FinanceBankBoxRow.user_id == user_id))
        self._session.add_all(rows)
        self._session.flush()

    def add_bank_row(self, row: FinanceBankAccessRow | FinanceBankLinkRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_bank_row(self, row: FinanceBankAccessRow | FinanceBankLinkRow) -> None:
        self._session.delete(row)
        self._session.flush()

    # --- Lançamentos --------------------------------------------------------------

    def month_flows(
        self, user_id: uuid.UUID, *, start: date, end: date, cash: bool = False
    ) -> list[MonthFlowSum]:
        """Somas por mês, conta, categoria e sinal dos lançamentos fora de transferência, no
        próprio banco: o resumo de 6 meses não carrega linhas (nem as colunas cifradas)."""
        flow = _flows(user_id, start, end, cash=cash).c
        year = func.extract("year", flow.posted_on)
        month = func.extract("month", flow.posted_on)
        groups = (year, month, flow.account_id, flow.category_id, flow.outgoing)
        rows = self._session.execute(
            select(*groups, func.sum(flow.value))
            .where(
                # `cash`: tudo o que mexe no caixa, inclusive categorias fora dos totais.
                true() if cash else _counts_in_totals(user_id, flow.category_id),
                flow.value != 0,
            )
            .group_by(*groups)
        ).all()
        return [
            MonthFlowSum(int(y), int(m), account, category, Decimal(total))
            for y, m, account, category, _, total in rows
        ]

    def imported_months(self, user_id: uuid.UUID) -> list[ImportedMonth]:
        """Primeiro e último lançamento importado de cada conta em cada mês, com as
        transferências (também vieram no extrato), no banco e sem decifrar."""
        posted = FinanceTransactionRow.posted_on
        rows = self._session.execute(
            select(FinanceTransactionRow.account_id, func.min(posted), func.max(posted))
            .where(
                FinanceTransactionRow.user_id == user_id,
                FinanceTransactionRow.import_id.is_not(None),
            )
            .group_by(
                FinanceTransactionRow.account_id,
                func.extract("year", posted),
                func.extract("month", posted),
            )
        ).all()
        return [ImportedMonth(account, first, last) for account, first, last in rows]

    def day_flows(self, user_id: uuid.UUID, *, start: date, end: date) -> list[DayFlowSum]:
        """Somas por dia, conta, categoria e sinal fora de transferência (o calendário do
        mês), no banco, sem carregar linhas nem colunas cifradas."""
        flow = _flows(user_id, start, end).c
        groups = (flow.posted_on, flow.account_id, flow.category_id, flow.outgoing)
        rows = self._session.execute(
            select(*groups, func.sum(flow.value))
            .where(_counts_in_totals(user_id, flow.category_id), flow.value != 0)
            .group_by(*groups)
        ).all()
        return [
            DayFlowSum(day, account, category, Decimal(total))
            for day, account, category, _, total in rows
        ]

    def transactions(
        self,
        user_id: uuid.UUID,
        *,
        start: date | None = None,
        end: date | None = None,
        account_id: uuid.UUID | None = None,
        account_ids: Collection[uuid.UUID] | None = None,
    ) -> Sequence[FinanceTransactionRow]:
        conditions = [FinanceTransactionRow.user_id == user_id]
        if start is not None:
            conditions.append(FinanceTransactionRow.posted_on >= start)
        if end is not None:
            conditions.append(FinanceTransactionRow.posted_on <= end)
        if account_id is not None:
            conditions.append(FinanceTransactionRow.account_id == account_id)
        if account_ids is not None:  # vazio = nenhuma conta, não a pessoa inteira
            conditions.append(FinanceTransactionRow.account_id.in_(list(account_ids)))
        return self._session.scalars(
            select(FinanceTransactionRow)
            .where(*conditions)
            .order_by(
                FinanceTransactionRow.posted_on.desc(),
                FinanceTransactionRow.created_at.desc(),
                FinanceTransactionRow.id,
            )
        ).all()

    def categorized_spending(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> list[CategorizedSpending]:
        """As saídas com categoria do período (sem transferências), sem ler o que é cifrado."""
        flow = _flows(user_id, start, end).c
        found = self._session.execute(
            select(
                flow.id,
                flow.account_id,
                flow.category_id,
                flow.posted_on,
                flow.value,
                flow.reconciled,
            ).where(flow.value < 0, flow.outgoing, flow.category_id.is_not(None))
        ).all()
        return [
            CategorizedSpending(key, account, category, day, amount, checked)
            for key, account, category, day, amount, checked in found
            if category is not None
        ]

    def tag_limits(self, user_id: uuid.UUID) -> Sequence[FinanceTagLimitRow]:
        return self._session.scalars(
            select(FinanceTagLimitRow)
            .where(FinanceTagLimitRow.user_id == user_id)
            .order_by(func.lower(FinanceTagLimitRow.tag), FinanceTagLimitRow.id)
        ).all()

    def add_tag_limit(self, row: FinanceTagLimitRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_tag_limit(self, user_id: uuid.UUID, limit_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(FinanceTagLimitRow)
            .where(FinanceTagLimitRow.user_id == user_id, FinanceTagLimitRow.id == limit_id)
            .returning(FinanceTagLimitRow.id)
        )
        return found is not None

    def tagged_days(
        self, user_id: uuid.UUID, *, start: date, end: date
    ) -> list[tuple[date, uuid.UUID, Decimal, list[str]]]:
        """Só os lançamentos com etiqueta (sem transferências), do mais antigo ao mais
        novo, sem ler as colunas cifradas: (dia, conta, valor, etiquetas)."""
        row = FinanceTransactionRow
        linked = _linked(user_id)
        found = self._session.execute(
            select(row.posted_on, row.account_id, _own(linked), row.tags)
            .outerjoin(linked, linked.c.id == row.id)
            .where(
                row.user_id == user_id,
                row.posted_on >= start,
                row.posted_on <= end,
                row.transfer_id.is_(None),
                func.cardinality(row.tags) > 0,
            )
            .order_by(row.posted_on, row.created_at, row.id.desc())
        ).all()
        return [(day, account, amount, list(tags)) for day, account, amount, tags in found]

    def card_sums(
        self, user_id: uuid.UUID, account_id: uuid.UUID, *, bought_before: date, paid_before: date
    ) -> tuple[Decimal, Decimal]:
        """No banco, sem carregar linhas: o líquido das compras e estornos (fora de
        transferência) antes de `bought_before` e o que entrou por transferência (pagamentos)
        antes de `paid_before`."""
        row = FinanceTransactionRow
        bought = case(
            (and_(row.transfer_id.is_(None), row.posted_on < bought_before), row.amount), else_=0
        )
        paid = case(
            (
                and_(row.transfer_id.is_not(None), row.amount > 0, row.posted_on < paid_before),
                row.amount,
            ),
            else_=0,
        )
        found = self._session.execute(
            select(func.coalesce(func.sum(bought), 0), func.coalesce(func.sum(paid), 0)).where(
                row.user_id == user_id, row.account_id == account_id
            )
        ).one()
        return Decimal(found[0]), Decimal(found[1])

    def monthly_flows(self, user_id: uuid.UUID) -> Sequence[tuple[uuid.UUID, date, Decimal]]:
        """No banco: (conta, primeiro dia do mês, soma do mês), só desde a data do saldo
        inicial de cada conta, menos no cartão, em que tudo conta (como em `account_totals`)."""
        row = FinanceTransactionRow
        month = cast(func.date_trunc("month", row.posted_on), Date)
        found = self._session.execute(
            select(row.account_id, month, func.sum(row.amount))
            .join(
                FinanceAccountRow,
                (FinanceAccountRow.user_id == row.user_id)
                & (FinanceAccountRow.id == row.account_id),
            )
            .where(
                row.user_id == user_id,
                (FinanceAccountRow.kind == "credit_card")
                | (row.posted_on >= FinanceAccountRow.opening_date),
            )
            .group_by(row.account_id, month)
        ).all()
        return [(account, first, Decimal(total)) for account, first, total in found]

    def moved_until(self, user_id: uuid.UUID, account_id: uuid.UUID, day: date) -> Decimal:
        """Soma de tudo o que mexeu na conta até `day` (inclusive), no banco."""
        total = self._session.scalar(
            select(func.coalesce(func.sum(FinanceTransactionRow.amount), 0)).where(
                FinanceTransactionRow.user_id == user_id,
                FinanceTransactionRow.account_id == account_id,
                FinanceTransactionRow.posted_on <= day,
            )
        )
        return Decimal(total or 0)

    def transaction(
        self, user_id: uuid.UUID, transaction_id: uuid.UUID
    ) -> FinanceTransactionRow | None:
        return self._session.scalar(
            select(FinanceTransactionRow).where(
                FinanceTransactionRow.user_id == user_id,
                FinanceTransactionRow.id == transaction_id,
            )
        )

    def count_transactions(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceTransactionRow, user_id)

    def existing_keys(
        self, user_id: uuid.UUID, account_id: uuid.UUID, keys: Sequence[str]
    ) -> set[str]:
        found: set[str] = set()
        for start in range(0, len(keys), _BATCH):
            found.update(
                self._session.scalars(
                    select(FinanceTransactionRow.dedupe_key).where(
                        FinanceTransactionRow.user_id == user_id,
                        FinanceTransactionRow.account_id == account_id,
                        FinanceTransactionRow.dedupe_key.in_(keys[start : start + _BATCH]),
                    )
                )
            )
        return found

    def transactions_by_keys(
        self, user_id: uuid.UUID, account_id: uuid.UUID, keys: Sequence[str]
    ) -> Sequence[FinanceTransactionRow]:
        """Os lançamentos da conta com essas chaves (até o que cabe numa consulta)."""
        row = FinanceTransactionRow
        return [
            found
            for start in range(0, len(keys), _BATCH)
            for found in self._session.scalars(
                select(row).where(
                    row.user_id == user_id,
                    row.account_id == account_id,
                    row.dedupe_key.in_(keys[start : start + _BATCH]),
                )
            )
        ]

    def add_transactions(
        self, user_id: uuid.UUID, import_id: uuid.UUID | None, items: Sequence[NewTransaction]
    ) -> list[uuid.UUID]:
        """Insere ignorando chaves já existentes na conta (idempotente); ids que entraram."""
        inserted: list[uuid.UUID] = []
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "account_id": item.account_id,
                "import_id": import_id,
                "posted_on": item.posted_on,
                "amount": item.amount,
                "description": item.description,
                "note": item.note,
                "title": item.title,
                "tags": list(item.tags),
                "reconciled": item.reconciled,
                "category_id": item.category_id,
                "subcategory_id": item.subcategory_id,
                "category_source": item.category_source,
                "origin": item.origin,
                "dedupe_key": item.dedupe_key,
            }
            for item in items
        ]
        for start in range(0, len(rows), _BATCH):
            inserted.extend(
                self._session.scalars(
                    insert(FinanceTransactionRow)
                    .values(rows[start : start + _BATCH])
                    .on_conflict_do_nothing(index_elements=["account_id", "dedupe_key"])
                    .returning(FinanceTransactionRow.id)
                ).all()
            )
        return inserted

    def update_transaction(
        self, user_id: uuid.UUID, transaction_id: uuid.UUID, changes: dict[str, object]
    ) -> None:
        # "fetch": quem leu a linha antes (recompute) vê os valores novos.
        self._session.execute(
            update(FinanceTransactionRow)
            .where(
                FinanceTransactionRow.user_id == user_id,
                FinanceTransactionRow.id == transaction_id,
            )
            .values(changes)
            .execution_options(synchronize_session="fetch")
        )

    def set_subcategory(
        self, user_id: uuid.UUID, ids: Sequence[uuid.UUID], subcategory_id: uuid.UUID
    ) -> None:
        """A mesma subcategoria em vários que estão sem ela; a categoria deles já é a dela."""
        row = FinanceTransactionRow
        for start in range(0, len(ids), _BATCH):
            self._session.execute(
                update(row)
                .where(
                    row.user_id == user_id,
                    row.id.in_(list(ids[start : start + _BATCH])),
                    row.subcategory_id.is_(None),
                )
                .values(subcategory_id=subcategory_id)
                .execution_options(synchronize_session="fetch")
            )

    def set_category(
        self,
        user_id: uuid.UUID,
        ids: Sequence[uuid.UUID],
        category_id: uuid.UUID | None,
        source: str | None,
    ) -> None:
        """A mesma categoria (e origem da escolha) em vários lançamentos, em lotes."""
        for start in range(0, len(ids), _BATCH):
            self._session.execute(
                update(FinanceTransactionRow)
                .where(
                    FinanceTransactionRow.user_id == user_id,
                    FinanceTransactionRow.id.in_(list(ids[start : start + _BATCH])),
                )
                .values(
                    category_id=category_id,
                    category_source=source,
                    # A subcategoria é da categoria: trocou uma, a outra sai.
                    subcategory_id=case(
                        (
                            FinanceTransactionRow.category_id == category_id,
                            FinanceTransactionRow.subcategory_id,
                        ),
                        else_=None,
                    ),
                )
                .execution_options(synchronize_session="fetch")
            )

    def transactions_by_ids(
        self, user_id: uuid.UUID, ids: Collection[uuid.UUID]
    ) -> Sequence[FinanceTransactionRow]:
        if not ids:
            return []
        return self._session.scalars(
            select(FinanceTransactionRow).where(
                FinanceTransactionRow.user_id == user_id, FinanceTransactionRow.id.in_(list(ids))
            )
        ).all()

    def entries_to_remember(self, user_id: uuid.UUID) -> Sequence[FinanceTransactionRow]:
        row = FinanceTransactionRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id, row.reminder.is_not(None))
        ).all()

    def entries_with_way(self, user_id: uuid.UUID) -> Sequence[FinanceTransactionRow]:
        """Os que têm a forma de pagamento dita pela pessoa."""
        row = FinanceTransactionRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id, row.paid_with.is_not(None))
        ).all()

    def entries_with_people(self, user_id: uuid.UUID) -> Sequence[FinanceTransactionRow]:
        """Do mais novo ao mais antigo."""
        row = FinanceTransactionRow
        return self._session.scalars(
            select(row)
            .where(row.user_id == user_id, row.related.is_not(None))
            .order_by(row.posted_on.desc(), row.id)
        ).all()

    def transactions_where(
        self,
        user_id: uuid.UUID,
        *,
        transfer_ids: Collection[uuid.UUID] = (),
        category_id: uuid.UUID | None = None,
        source: str | None = None,
        account_id: uuid.UUID | None = None,
        import_id: uuid.UUID | None = None,
    ) -> Sequence[FinanceTransactionRow]:
        """Lançamentos da pessoa por um critério (transferências, categoria e origem, conta
        ou importação): para reaplicar regras só no que pode ter mudado. Sem critério é erro
        (seria a pessoa inteira)."""
        conditions = [FinanceTransactionRow.user_id == user_id]
        if transfer_ids:
            conditions.append(FinanceTransactionRow.transfer_id.in_(list(transfer_ids)))
        if category_id is not None:
            conditions.append(FinanceTransactionRow.category_id == category_id)
        if source is not None:
            conditions.append(FinanceTransactionRow.category_source == source)
        if account_id is not None:
            conditions.append(FinanceTransactionRow.account_id == account_id)
        if import_id is not None:
            conditions.append(FinanceTransactionRow.import_id == import_id)
        if len(conditions) == 1:
            msg = "transactions_where needs a criterion"
            raise ValueError(msg)
        return self._session.scalars(select(FinanceTransactionRow).where(*conditions)).all()

    def delete_transaction(self, user_id: uuid.UUID, transaction_id: uuid.UUID) -> None:
        self._session.execute(
            delete(FinanceTransactionRow).where(
                FinanceTransactionRow.user_id == user_id,
                FinanceTransactionRow.id == transaction_id,
            )
        )

    # --- Reembolsos ligados ---------------------------------------------------------

    def linked_amounts(self, user_id: uuid.UUID) -> dict[uuid.UUID, Decimal]:
        """Por lançamento, o que os reembolsos ligados somam ao valor do banco."""
        linked = _linked(user_id)
        found = self._session.execute(select(linked.c.id, linked.c.delta)).all()
        return {key: Decimal(delta) for key, delta in found}

    def undecided(
        self, user_id: uuid.UUID, categories: Collection[uuid.UUID]
    ) -> list[tuple[uuid.UUID, date]]:
        """Os lançamentos que ainda não dizem o que são, de qualquer mês, conta ou cartão: sem
        categoria (ou numa de `categories`), fora de transferência e com valor a explicar. O
        troco de um reembolso já ligado não conta (`domain/finance/matching.is_change`)."""
        row, linked = FinanceTransactionRow, _linked(user_id)
        left = func.abs(row.amount + func.coalesce(linked.c.delta, 0))
        change = func.least(CHANGE_LIMIT, func.abs(row.amount) * CHANGE_SHARE)
        found = self._session.execute(
            select(row.id, row.posted_on)
            .outerjoin(linked, linked.c.id == row.id)
            .where(
                row.user_id == user_id,
                row.transfer_id.is_(None),
                or_(row.category_id.is_(None), row.category_id.in_(list(categories))),
                left > 0,
                or_(linked.c.id.is_(None), left > change),
                # Dividido sem parte da pessoa: não há o que categorizar.
                or_(row.own_share.is_(None), row.own_share > 0),
            )
        ).all()
        return [(key, on) for key, on in found]

    def shared_expenses(self, user_id: uuid.UUID) -> Sequence[FinanceTransactionRow]:
        """Os gastos divididos, do mais novo para o mais antigo."""
        row = FinanceTransactionRow
        return self._session.scalars(
            select(row)
            .where(row.user_id == user_id, row.own_share.is_not(None), row.transfer_id.is_(None))
            .order_by(row.posted_on.desc(), row.created_at.desc(), row.id)
        ).all()

    def reimbursements(self, user_id: uuid.UUID) -> Sequence[FinanceReimbursementRow]:
        row = FinanceReimbursementRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.created_at, row.id)
        ).all()

    def add_reimbursement(self, row: FinanceReimbursementRow) -> FinanceReimbursementRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_reimbursement(self, user_id: uuid.UUID, reimbursement_id: uuid.UUID) -> bool:
        row = FinanceReimbursementRow
        found = self._session.scalar(
            delete(row).where(row.user_id == user_id, row.id == reimbursement_id).returning(row.id)
        )
        return found is not None

    def moved_by_month(
        self,
        user_id: uuid.UUID,
        categories: Collection[uuid.UUID],
        accounts: Collection[uuid.UUID],
        end: date,
    ) -> list[tuple[int, int, uuid.UUID, Decimal, Decimal, int]]:
        """Por ano, mês e categoria: quanto saiu, quanto entrou (positivos) e em quantos."""
        row, zero = FinanceTransactionRow, Decimal(0)
        year, month = func.extract("year", row.posted_on), func.extract("month", row.posted_on)
        out = func.coalesce(func.sum(row.amount).filter(row.amount < 0), zero)
        into = func.coalesce(func.sum(row.amount).filter(row.amount > 0), zero)
        found = self._session.execute(
            select(year, month, row.category_id, out, into, func.count())
            .where(
                row.user_id == user_id,
                row.transfer_id.is_(None),
                row.category_id.in_(list(categories)),
                row.account_id.in_(list(accounts)),
                row.posted_on <= end,
            )
            .group_by(year, month, row.category_id)
        ).all()
        return [
            (int(y), int(m), category, -Decimal(o), Decimal(i), count)
            for y, m, category, o, i, count in found
            if category is not None
        ]

    def receivables(self, user_id: uuid.UUID) -> Sequence[FinanceReceivableRow]:
        row = FinanceReceivableRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.remind_on, row.id)
        ).all()

    def receivable(
        self, user_id: uuid.UUID, receivable_id: uuid.UUID
    ) -> FinanceReceivableRow | None:
        row = FinanceReceivableRow
        return self._session.scalar(
            select(row).where(row.user_id == user_id, row.id == receivable_id)
        )

    def add_receivable(self, row: FinanceReceivableRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_receivable(self, row: FinanceReceivableRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def payables(self, user_id: uuid.UUID) -> Sequence[FinancePayableRow]:
        row = FinancePayableRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.created_at, row.id)
        ).all()

    def payable(self, user_id: uuid.UUID, payable_id: uuid.UUID) -> FinancePayableRow | None:
        row = FinancePayableRow
        return self._session.scalar(select(row).where(row.user_id == user_id, row.id == payable_id))

    def add_payable(self, row: FinancePayableRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_payable(self, row: FinancePayableRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def income_credits(self, user_id: uuid.UUID) -> Sequence[FinanceIncomeCreditRow]:
        row = FinanceIncomeCreditRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.created_at, row.id)
        ).all()

    def add_income_credit(self, row: FinanceIncomeCreditRow) -> None:
        self._session.add(row)
        self._session.flush()

    def spend_income_credit(self, row: FinanceIncomeCreditRow, value: Decimal) -> None:
        """Tira `value` do crédito; o que zera some."""
        if value >= row.amount:
            self._session.delete(row)
        else:
            row.amount -= value
        self._session.flush()

    def box_uses(self, user_id: uuid.UUID) -> Sequence[FinanceBoxUseRow]:
        row = FinanceBoxUseRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.created_at, row.id)
        ).all()

    def set_box_uses(
        self, user_id: uuid.UUID, withdrawal_id: uuid.UUID, expense_ids: Collection[uuid.UUID]
    ) -> None:
        """Troca as compras deste resgate pelas dadas."""
        row = FinanceBoxUseRow
        self._session.execute(
            delete(row).where(row.user_id == user_id, row.withdrawal_id == withdrawal_id)
        )
        self._session.add_all(
            row(user_id=user_id, withdrawal_id=withdrawal_id, expense_id=key) for key in expense_ids
        )
        self._session.flush()

    # --- Saldo conferido e mês fechado ------------------------------------------------

    def balance_checks(self, user_id: uuid.UUID) -> Sequence[FinanceBalanceCheckRow]:
        row = FinanceBalanceCheckRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.month, row.account_id)
        ).all()

    def add_balance_check(self, row: FinanceBalanceCheckRow) -> None:
        self._session.add(row)
        self._session.flush()

    def invoice_checks(self, user_id: uuid.UUID) -> Sequence[FinanceInvoiceCheckRow]:
        row = FinanceInvoiceCheckRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.month, row.account_id)
        ).all()

    def add_invoice_check(self, row: FinanceInvoiceCheckRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_invoice_check(self, row: FinanceInvoiceCheckRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def entry_changes(
        self, user_id: uuid.UUID, transaction_id: uuid.UUID | None = None
    ) -> Sequence[FinanceEntryChangeRow]:
        """Do mais antigo ao mais novo, na ordem em que o banco escreveu."""
        row = FinanceEntryChangeRow
        query = select(row).where(row.user_id == user_id)
        if transaction_id is not None:
            query = query.where(row.transaction_id == transaction_id)
        return self._session.scalars(query.order_by(row.id)).all()

    def split_rules(self, user_id: uuid.UUID) -> Sequence[FinanceSplitRuleRow]:
        row = FinanceSplitRuleRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.created_at, row.id)
        ).all()

    def add_split_rule(self, row: FinanceSplitRuleRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_split_rule(self, row: FinanceSplitRuleRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def closed_months(self, user_id: uuid.UUID) -> Sequence[FinanceClosedMonthRow]:
        row = FinanceClosedMonthRow
        return self._session.scalars(
            select(row).where(row.user_id == user_id).order_by(row.month)
        ).all()

    def add_closed_month(self, row: FinanceClosedMonthRow) -> None:
        self._session.add(row)
        self._session.flush()

    def delete_closed_month(self, row: FinanceClosedMonthRow) -> None:
        self._session.delete(row)
        self._session.flush()

    def balance_days(
        self, user_id: uuid.UUID, end: date
    ) -> list[tuple[uuid.UUID, date, Decimal, Decimal]]:
        """Por conta (sem cartão) e dia, desde o saldo inicial até `end`: quanto entrou e
        quanto saiu (positivos), com transferências, caixinha e ajustes. É o saldo do banco."""
        row, account = FinanceTransactionRow, FinanceAccountRow
        into = func.coalesce(func.sum(row.amount).filter(row.amount > 0), 0)
        out = func.coalesce(func.sum(row.amount).filter(row.amount < 0), 0)
        found = self._session.execute(
            select(row.account_id, row.posted_on, into, out)
            .join(account, and_(account.user_id == row.user_id, account.id == row.account_id))
            .where(
                row.user_id == user_id,
                account.kind != "credit_card",
                row.posted_on >= account.opening_date,
                row.posted_on <= end,
            )
            .group_by(row.account_id, row.posted_on)
            .order_by(row.account_id, row.posted_on)
        ).all()
        return [(key, day, Decimal(i), -Decimal(o)) for key, day, i, o in found]

    def amounts_between(
        self, user_id: uuid.UUID, start: date, end: date
    ) -> list[tuple[uuid.UUID, uuid.UUID, date, Decimal, str, bool]]:
        """(id, conta, dia, valor, origem, é transferência), sem as colunas cifradas."""
        row = FinanceTransactionRow
        found = self._session.execute(
            select(
                row.id,
                row.account_id,
                row.posted_on,
                row.amount,
                row.origin,
                row.transfer_id.is_not(None),
            )
            .where(row.user_id == user_id, row.posted_on >= start, row.posted_on <= end)
            .order_by(row.posted_on, row.id)
        ).all()
        return [(i, a, d, Decimal(v), o, bool(t)) for i, a, d, v, o, t in found]

    def link_transfer(self, user_id: uuid.UUID, ids: Sequence[uuid.UUID]) -> uuid.UUID:
        """Os dois lados passam a ser uma transferência (sem categoria: não é gasto)."""
        group = uuid.uuid4()
        self._session.execute(
            update(FinanceTransactionRow)
            .where(FinanceTransactionRow.user_id == user_id, FinanceTransactionRow.id.in_(ids))
            .values(transfer_id=group, category_id=None, category_source=None, subcategory_id=None)
        )
        for key in ids:
            self.set_parts(user_id, key, [])
        return group

    def unlink_transfers(self, user_id: uuid.UUID, groups: Collection[uuid.UUID]) -> int:
        """Desfaz várias transferências num comando só. Quantos lançamentos soltou."""
        if not groups:
            return 0
        return len(
            self._session.scalars(
                update(FinanceTransactionRow)
                .where(
                    FinanceTransactionRow.user_id == user_id,
                    FinanceTransactionRow.transfer_id.in_(list(groups)),
                )
                .values(transfer_id=None)
                .returning(FinanceTransactionRow.id)
                .execution_options(synchronize_session="fetch")
            ).all()
        )

    # --- Regras -------------------------------------------------------------------

    def rules(self, user_id: uuid.UUID) -> Sequence[FinanceRuleRow]:
        return self._session.scalars(
            select(FinanceRuleRow)
            .where(FinanceRuleRow.user_id == user_id)
            .order_by(FinanceRuleRow.created_at, FinanceRuleRow.id)
        ).all()

    def rule(self, user_id: uuid.UUID, rule_id: uuid.UUID) -> FinanceRuleRow | None:
        return self._session.scalar(
            select(FinanceRuleRow).where(
                FinanceRuleRow.user_id == user_id, FinanceRuleRow.id == rule_id
            )
        )

    def add_rule(self, row: FinanceRuleRow) -> FinanceRuleRow:
        self._session.add(row)
        self._session.flush()
        return row

    def delete_rule(self, user_id: uuid.UUID, rule_id: uuid.UUID) -> bool:
        found = self._session.scalar(
            delete(FinanceRuleRow)
            .where(FinanceRuleRow.user_id == user_id, FinanceRuleRow.id == rule_id)
            .returning(FinanceRuleRow.id)
        )
        return found is not None

    def count_rules(self, user_id: uuid.UUID) -> int:
        return self._count(FinanceRuleRow, user_id)

    # --- Comprovantes -----------------------------------------------------------------
    # O conteúdo (cifrado) só é lido no download: as listas não o carregam.

    def add_attachment(
        self,
        user_id: uuid.UUID,
        transaction_id: uuid.UUID,
        *,
        kind: str,
        size_bytes: int,
        content: bytes,
    ) -> FinanceAttachmentRow:
        row = FinanceAttachmentRow(
            user_id=user_id,
            transaction_id=transaction_id,
            kind=kind,
            size_bytes=size_bytes,
            content=content,
        )
        self._session.add(row)
        self._session.flush()
        return row

    def attachments(
        self, user_id: uuid.UUID, transaction_id: uuid.UUID | None = None
    ) -> Sequence[FinanceAttachmentRow]:
        """Os da pessoa (de um lançamento, se informado), do mais antigo ao mais novo."""
        query = select(FinanceAttachmentRow).where(FinanceAttachmentRow.user_id == user_id)
        if transaction_id is not None:
            query = query.where(FinanceAttachmentRow.transaction_id == transaction_id)
        order = (FinanceAttachmentRow.created_at, FinanceAttachmentRow.id)
        return self._session.scalars(query.order_by(*order)).all()

    def attachment(
        self, user_id: uuid.UUID, attachment_id: uuid.UUID, *, with_content: bool = False
    ) -> FinanceAttachmentRow | None:
        query = select(FinanceAttachmentRow).where(
            FinanceAttachmentRow.user_id == user_id, FinanceAttachmentRow.id == attachment_id
        )
        if with_content:
            query = query.options(undefer(FinanceAttachmentRow.content))
        return self._session.scalar(query)

    def count_attachments(self, user_id: uuid.UUID, transaction_id: uuid.UUID | None = None) -> int:
        query = (
            select(func.count())
            .select_from(FinanceAttachmentRow)
            .where(FinanceAttachmentRow.user_id == user_id)
        )
        if transaction_id is not None:
            query = query.where(FinanceAttachmentRow.transaction_id == transaction_id)
        return self._session.scalar(query) or 0

    def delete_attachment(self, user_id: uuid.UUID, attachment_id: uuid.UUID) -> bool:
        result = self._session.execute(
            delete(FinanceAttachmentRow).where(
                FinanceAttachmentRow.user_id == user_id, FinanceAttachmentRow.id == attachment_id
            )
        )
        return bool(getattr(result, "rowcount", 0))

    def _count(
        self,
        table: type[FinanceAccountRow]
        | type[FinanceCategoryRow]
        | type[FinanceTransactionRow]
        | type[FinanceRuleRow]
        | type[FinanceBudgetRow]
        | type[FinanceBudgetGroupRow]
        | type[FinanceForecastRow]
        | type[FinanceLoanRow]
        | type[FinanceRewardRow]
        | type[FinanceWarrantyRow]
        | type[FinanceRecurringRow],
        user_id: uuid.UUID,
    ) -> int:
        return (
            self._session.scalar(
                select(func.count()).select_from(table).where(table.user_id == user_id)
            )
            or 0
        )
