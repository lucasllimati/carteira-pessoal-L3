"""Lançamentos avulsos: listar o extrato e criar, editar ou excluir compras e vendas.

- Editar e excluir só valem para lançamentos **manuais** (`import_id` nulo); os
  importados saem desfazendo a importação inteira.
- Toda mudança trava o usuário (como a importação) e revalida o ledger inteiro: se uma
  venda posterior ficar maior que a posição, o erro sobe e nada é gravado.
- Auditoria: ação + ticker e tipo (sem valores).
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime

from carteira.adapters.persistence.models import TradeRow
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.application.asset_settings import forget_orphans
from carteira.application.dedupe import first_free_key, trade_fields
from carteira.application.limits import (
    MAX_TRADES_PER_USER,
    check_trade_ranges,
    require_room,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.ticker_alias import resolve

_SIDE_LABEL = {TradeSide.BUY: "compra", TradeSide.SELL: "venda"}


class TradeNotFoundError(DomainError):
    """Lançamento inexistente ou de outro usuário."""


class ImportedTradeError(DomainError):
    """Lançamento importado: sai desfazendo a importação."""


class TradeInUseError(DomainError):
    """Excluir deixaria uma venda posterior maior que a posição."""


@dataclass(frozen=True, slots=True)
class TradeView:
    id: uuid.UUID
    trade: Trade
    import_id: uuid.UUID | None
    import_file_name: str | None
    created_at: datetime

    @property
    def total(self) -> Money:
        """Compra: o que saiu (com custos). Venda: o que entrou (líquido de custos)."""
        if self.trade.side is TradeSide.BUY:
            return self.trade.gross_value + self.trade.fees
        return self.trade.gross_value - self.trade.fees


def list_trades(repo: LedgerRepository, user_id: uuid.UUID) -> list[TradeView]:
    names = {row.id: row.file_name for row in repo.list_imports(user_id)}
    views = [
        TradeView(
            id=row.id,
            trade=Trade(
                trade_date=row.trade_date,
                ticker=row.ticker,
                side=TradeSide(row.side),
                quantity=row.quantity,
                unit_price=Money(row.unit_price, Currency(row.currency)),
                fees=Money(row.fees, Currency(row.currency)),
            ),
            import_id=row.import_id,
            import_file_name=names.get(row.import_id) if row.import_id else None,
            created_at=row.created_at,
        )
        for row in repo.list_trade_rows(user_id)
    ]
    # Extrato: mais recente primeiro.
    return sorted(views, key=lambda v: (v.trade.trade_date, v.created_at), reverse=True)


def _insert(repo: LedgerRepository, user_id: uuid.UUID, trade: Trade) -> uuid.UUID:
    key = first_free_key(trade_fields(trade), lambda keys: repo.existing_keys(user_id, keys))
    return repo.add_trade(user_id, trade, key)


def _summary(trade: Trade) -> str:
    return f"{trade.ticker} {_SIDE_LABEL[trade.side]} em {trade.trade_date:%d/%m/%Y}"


def create_trade(
    repo: LedgerRepository, audit: AuditRepository, user_id: uuid.UUID, trade: Trade
) -> uuid.UUID:
    check_trade_ranges([trade])
    repo.lock_user(user_id)
    require_room(repo.count_trades(user_id), 1, MAX_TRADES_PER_USER)
    trade_id = _insert(repo, user_id, trade)
    repo.reapply_aliases(user_id, {trade.ticker})  # código antigo vira o de hoje (ADR 0013)
    build_portfolio(repo.list_ledger(user_id))  # erro desfaz a transação inteira
    audit.record(user_id, "trade.created", _summary(trade))
    return trade_id


def _manual_row_or_raise(
    repo: LedgerRepository, user_id: uuid.UUID, trade_id: uuid.UUID
) -> TradeRow:
    row = repo.get_trade(user_id, trade_id)
    if row is None:
        raise TradeNotFoundError("Lançamento não encontrado.")
    if row.import_id is not None:
        raise ImportedTradeError(
            "Lançamentos importados só saem desfazendo a importação, em Importar."
        )
    return row


def update_trade(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    trade_id: uuid.UUID,
    trade: Trade,
) -> uuid.UUID:
    """Substitui um lançamento manual (o id muda; o extrato é relido em seguida)."""
    check_trade_ranges([trade])
    repo.lock_user(user_id)
    row = _manual_row_or_raise(repo, user_id, trade_id)
    today = resolve(repo.ticker_aliases(user_id), trade.ticker)
    if row.ticker_before is not None and today == row.ticker:
        trade = replace(trade, ticker=row.ticker_before)  # mesmo papel: guarda o original
    repo.delete_trade(user_id, trade_id)
    new_id = _insert(repo, user_id, trade)
    repo.reapply_aliases(user_id, {trade.ticker})
    build_portfolio(repo.list_ledger(user_id))
    forget_orphans(repo, audit, user_id)  # o código do ativo pode ter mudado
    audit.record(user_id, "trade.updated", _summary(trade))
    return new_id


def delete_trade(
    repo: LedgerRepository, audit: AuditRepository, user_id: uuid.UUID, trade_id: uuid.UUID
) -> None:
    repo.lock_user(user_id)
    row = _manual_row_or_raise(repo, user_id, trade_id)
    summary = f"{row.ticker} {_SIDE_LABEL[TradeSide(row.side)]} em {row.trade_date:%d/%m/%Y}"
    repo.delete_trade(user_id, trade_id)
    try:
        build_portfolio(repo.list_ledger(user_id))
    except DomainError:
        raise TradeInUseError(
            "Não dá para excluir: vendas posteriores dependem deste lançamento."
        ) from None
    forget_orphans(repo, audit, user_id)
    audit.record(user_id, "trade.deleted", summary)
