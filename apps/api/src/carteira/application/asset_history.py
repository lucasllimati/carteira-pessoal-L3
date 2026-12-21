"""Histórico de um ativo da carteira em uso (`domain/portfolio/asset_history.py`), com a
origem de cada linha (arquivo, à mão, nota de corretagem ou estimado) para a pessoa
saber onde corrigir. Ativo sem nada nesta carteira = `AssetNotFoundError` (404)."""

import uuid
from dataclasses import dataclass

from carteira.adapters.persistence.repositories import (
    NOTE_SOURCE,
    CorporateEventRepository,
    IncomeRepository,
    LedgerRepository,
    NoteShare,
    to_corporate_event,
    to_income_event,
)
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import LedgerEntry, normalize_ticker
from carteira.domain.portfolio.asset_history import HistoryRow, asset_history


class AssetNotFoundError(DomainError):
    """O ativo não tem nada nesta carteira."""


@dataclass(frozen=True, slots=True)
class HistoryItem:
    row: HistoryRow
    id: uuid.UUID
    source: str  # import, manual, note ou auto (provento estimado)
    note: NoteShare | None = None  # a nota aplicada na negociação (taxas rateadas)


def load_asset_history(
    ledger_repo: LedgerRepository,
    events_repo: CorporateEventRepository,
    income_repo: IncomeRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> list[HistoryItem]:
    code = normalize_ticker(ticker)
    sources: dict[str, tuple[uuid.UUID, str]] = {}
    ledger: list[tuple[str, LedgerEntry]] = []
    for trade_id, trade, origin in ledger_repo.list_trades_with_source(user_id, ticker=code):
        if trade.ticker == code:
            source = "manual" if origin is None else "note" if origin == NOTE_SOURCE else "import"
            sources[str(trade_id)] = (trade_id, source)
            ledger.append((str(trade_id), trade))
    for event_row in events_repo.list_rows(user_id, ticker=code):
        if event_row.ticker == code:
            source = "import" if event_row.import_id else "manual"
            sources[str(event_row.id)] = (event_row.id, source)
            ledger.append((str(event_row.id), to_corporate_event(event_row)))
    income: list[tuple[str, IncomeEvent]] = []
    for row in income_repo.list_rows(user_id, ticker=code):
        if row.ticker == code:
            origin = "auto" if row.origin == "auto" else "import" if row.import_id else "manual"
            sources[str(row.id)] = (row.id, origin)
            income.append((str(row.id), to_income_event(row)))
    if not sources:
        raise AssetNotFoundError("Ativo sem lançamentos nesta carteira.")
    notes = ledger_repo.note_shares(user_id, [uuid.UUID(ref) for ref, _ in ledger])
    return [
        HistoryItem(row, *sources[row.ref], note=notes.get(sources[row.ref][0]))
        for row in asset_history(ledger, income, code)
    ]
