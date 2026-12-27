"""Lixeira de 30 dias (ideia K4): compras e vendas, proventos, investimentos e lançamentos de
Finanças apagados um a um, para pôr de volta.

- Pôr de volta passa pelas mesmas conferências de lançar: posição que não fecha, mês fechado ou
  um igual já lançado recusam, e nada muda.
- O de arquivo deixa de estar na lista de excluídos: importar de novo não o repete.
- Não voltam os laços com outros lançamentos (transferência, reembolso, comprovante, recorrente).
- A importação desfeita não passa por aqui: basta importar de novo.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from carteira.adapters.persistence.models import (
    CustomClassRow,
    DeletedItemRow,
    FinanceAccountRow,
    FinanceCategoryRow,
    FinanceImportRow,
    FinanceSubcategoryRow,
    FinanceTransactionPartRow,
    FinanceTransactionRow,
    HoldingEntryRow,
    HoldingRow,
    ImportRow,
    IncomeEventRow,
    TradeRow,
)
from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.adapters.persistence.trash import TrashRepository, load
from carteira.application.account import JsonValue
from carteira.application.finance.context import DESCRIPTION, TITLE, Finance
from carteira.application.finance.transactions import refuse_if_closed
from carteira.application.holdings import FIXED_INCOME_LINE, statement_keys
from carteira.application.revalidate import revalidate
from carteira.domain.errors import DomainError

KEEP = timedelta(days=30)


class TrashNotFoundError(DomainError):
    """Item que não está na lixeira da pessoa."""


class TrashConflictError(DomainError):
    """O item não cabe mais: algo de que ele depende mudou."""


@dataclass(frozen=True, slots=True)
class TrashView:
    id: uuid.UUID
    kind: str
    name: str
    side: str | None  # compra ou venda; tipo do provento
    on_date: date | None
    amount: Decimal | None
    currency: str | None
    count: int  # quantos de uma vez (a planilha apaga em lote)
    deleted_at: datetime
    until: datetime


@dataclass(slots=True)
class Trash:
    repo: TrashRepository
    fin: Finance
    ledger_of: Callable[[uuid.UUID], LedgerRepository]


def list_trash(ctx: Trash, now: datetime) -> list[TrashView]:
    money = {row.id: row.currency for row in ctx.fin.repo.accounts(ctx.fin.user_id)}
    return [
        _view(ctx, item, money)
        for item in ctx.repo.list_for(ctx.fin.user_id)
        if item.created_at >= now - KEEP
    ]


def _view(ctx: Trash, item: DeletedItemRow, money: dict[uuid.UUID, str]) -> TrashView:
    first = load(item.rows[0])
    name, side, on_date, amount, currency = "", None, None, None, None
    count = 1
    match first:
        case TradeRow():
            name, side, on_date, currency = (
                first.ticker,
                first.side,
                first.trade_date,
                first.currency,
            )
            amount = first.quantity * first.unit_price
            count = len(item.rows)
        case IncomeEventRow():
            name, side, on_date, currency = (
                first.ticker,
                first.kind,
                first.pay_date,
                first.currency,
            )
            amount = first.amount
        case HoldingRow():
            name, currency = first.name, first.currency
        case FinanceTransactionRow():
            name = (
                ctx.fin.open(TITLE, first.title)
                if first.title
                else ctx.fin.open(DESCRIPTION, first.description)
            )
            on_date, amount = first.posted_on, first.amount
            currency = money.get(first.account_id, "BRL")
    return TrashView(
        id=item.id,
        kind=item.kind,
        name=name,
        side=side,
        on_date=on_date,
        amount=amount,
        currency=currency,
        count=count,
        deleted_at=item.created_at,
        until=item.created_at + KEEP,
    )


def export_trash(ctx: Trash, now: datetime) -> list[JsonValue]:
    """Para a exportação LGPD: o que ainda dá para pôr de volta, decifrado."""
    return [
        {
            "kind": item.kind,
            "name": item.name,
            "side": item.side,
            "date": None if item.on_date is None else item.on_date.isoformat(),
            "amount": None if item.amount is None else str(item.amount),
            "currency": item.currency,
            "count": item.count,
            "deleted_at": item.deleted_at.isoformat(),
        }
        for item in list_trash(ctx, now)
    ]


def put_back(ctx: Trash, item_id: uuid.UUID, now: datetime) -> None:
    fin = ctx.fin
    fin.repo.lock_user(fin.user_id)
    item = ctx.repo.get(fin.user_id, item_id)
    if item is None or item.created_at < now - KEEP:
        raise TrashNotFoundError("Este item não está mais na lixeira.")
    try:
        with fin.repo.savepoint():
            if item.kind == "transaction":
                _transaction(ctx, item)
            else:
                assert item.portfolio_id is not None  # noqa: S101 - só Finanças não tem carteira
                _investment(ctx, item, ctx.ledger_of(item.portfolio_id))
    except IntegrityError:
        raise TrashConflictError(
            "Não dá para pôr de volta: já existe um igual ou a conta em que ele estava foi apagada."
        ) from None
    ctx.repo.forget(fin.user_id, item_id)
    fin.audit.record(fin.user_id, "trash.restored", _LABEL[item.kind])


_LABEL = {
    "trade": "compra ou venda",
    "income": "provento",
    "holding": "investimento",
    "transaction": "lançamento",
}


def _transaction(ctx: Trash, item: DeletedItemRow) -> None:
    fin, user = ctx.fin, ctx.fin.user_id
    rows = [load(raw) for raw in item.rows]
    row, parts = rows[0], rows[1:]
    assert isinstance(row, FinanceTransactionRow)  # noqa: S101
    refuse_if_closed(fin, row.posted_on)
    if not ctx.repo.exists(FinanceAccountRow, user, row.account_id):
        raise TrashConflictError("A conta deste lançamento foi apagada.")
    row.transfer_id = None
    if row.import_id and not ctx.repo.exists(FinanceImportRow, user, row.import_id):
        row.import_id = None
    if row.category_id and not ctx.repo.exists(FinanceCategoryRow, user, row.category_id):
        row.category_id = row.category_source = row.subcategory_id = None
    if row.subcategory_id and not ctx.repo.exists(FinanceSubcategoryRow, user, row.subcategory_id):
        row.subcategory_id = None
    kept = [
        part
        for part in parts
        if isinstance(part, FinanceTransactionPartRow)
        and ctx.repo.exists(FinanceCategoryRow, user, part.category_id)
    ]
    ctx.repo.put_back([row, *kept])


def _investment(ctx: Trash, item: DeletedItemRow, ledger: LedgerRepository) -> None:
    user = ctx.fin.user_id
    rows = [load(raw) for raw in item.rows]
    for row in rows:
        if isinstance(row, TradeRow | IncomeEventRow | HoldingEntryRow):
            gone = row.import_id and not ctx.repo.exists(ImportRow, user, row.import_id)
            row.import_id = None if gone else row.import_id
        elif isinstance(row, HoldingRow) and row.custom_class_id:
            known = ctx.repo.exists(CustomClassRow, user, row.custom_class_id)
            row.custom_class_id = row.custom_class_id if known else None
    ctx.repo.put_back(rows)
    first = rows[0]
    if isinstance(first, HoldingRow):
        entries = [row for row in rows if isinstance(row, HoldingEntryRow)]
        ledger.include_again(user, FIXED_INCOME_LINE, statement_keys(first, entries))
        return
    traded = [row for row in rows if isinstance(row, TradeRow | IncomeEventRow)]
    ledger.include_again(user, item.kind, [row.dedupe_key for row in traded])
    if isinstance(first, TradeRow):
        try:
            revalidate(ledger, user, [row.ticker for row in traded])
        except DomainError:
            raise TrashConflictError(
                "Não dá para pôr de volta: a posição do ativo deixaria de fechar."
            ) from None


def forget(ctx: Trash, item_id: uuid.UUID) -> None:
    if not ctx.repo.forget(ctx.fin.user_id, item_id):
        raise TrashNotFoundError("Este item não está mais na lixeira.")


def empty(ctx: Trash) -> None:
    if ctx.repo.empty(ctx.fin.user_id):
        ctx.fin.audit.record(ctx.fin.user_id, "trash.emptied", "lixeira esvaziada")
