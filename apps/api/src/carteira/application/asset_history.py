"""Histórico de um ativo da carteira em uso (`domain/portfolio/asset_history.py`), com a
origem de cada linha (arquivo, à mão, nota de corretagem ou estimado) para a pessoa
saber onde corrigir. Ativo sem nada nesta carteira = `AssetNotFoundError` (404).

Os proventos dos códigos ligados (recibos e direitos de subscrição, ADR 0029: HGLG13 no
HGLG11) entram no histórico do principal com o código de origem (`code`) e a quantidade
de recibos que a pessoa tinha (ADR 0030)."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    NOTE_SOURCE,
    AssetGroupRepository,
    CorporateEventRepository,
    IncomeRepository,
    LedgerRepository,
    NoteShare,
    to_corporate_event,
    to_income_event,
)
from carteira.application.asset_groups import income_groups
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    normalize_ticker,
)
from carteira.domain.money import Money
from carteira.domain.portfolio.asset_history import HistoryRow, StepKind, asset_history
from carteira.domain.portfolio.rights import Conversion, rights_held_at


class AssetNotFoundError(DomainError):
    """O ativo não tem nada nesta carteira."""


@dataclass(frozen=True, slots=True)
class HistoryItem:
    row: HistoryRow
    id: uuid.UUID
    source: str  # import, manual, note ou auto (provento estimado)
    note: NoteShare | None = None  # a nota aplicada na negociação (taxas rateadas)
    institution: str | None = None  # a corretora da negociação


def load_asset_history(  # noqa: PLR0917 - repositórios, pessoa e código
    ledger_repo: LedgerRepository,
    events_repo: CorporateEventRepository,
    income_repo: IncomeRepository,
    user_id: uuid.UUID,
    ticker: str,
    groups: AssetGroupRepository | None = None,
) -> list[HistoryItem]:
    code = normalize_ticker(ticker)
    sources: dict[str, tuple[uuid.UUID, str]] = {}
    brokers: dict[str, str | None] = {}
    ledger: list[tuple[str, LedgerEntry]] = []
    for trade_id, trade, origin in ledger_repo.list_trades_with_source(user_id, ticker=code):
        if trade.ticker == code:
            source = "manual" if origin is None else "note" if origin == NOTE_SOURCE else "import"
            sources[str(trade_id)] = (trade_id, source)
            brokers[str(trade_id)] = trade.institution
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
    linked = _linked_income(ledger_repo, income_repo, groups, user_id, code, ledger, sources)
    if not sources:
        raise AssetNotFoundError("Ativo sem lançamentos nesta carteira.")
    notes = ledger_repo.note_shares(user_id, [uuid.UUID(ref) for ref, _ in ledger])
    rows = asset_history(ledger, income, code)
    if linked:
        rows = sorted([*rows, *linked], key=lambda row: row.day)  # estável: o mesmo dia segue
    return [
        HistoryItem(
            row,
            *sources[row.ref],
            note=notes.get(sources[row.ref][0]),
            institution=brokers.get(row.ref),
        )
        for row in rows
    ]


def _linked_income(  # noqa: PLR0917 - repositórios, a pessoa e o que já foi lido
    ledger_repo: LedgerRepository,
    income_repo: IncomeRepository,
    groups: AssetGroupRepository | None,
    user_id: uuid.UUID,
    code: str,
    ledger: Sequence[tuple[str, LedgerEntry]],
    sources: dict[str, tuple[uuid.UUID, str]],
) -> list[HistoryRow]:
    """Os proventos dos códigos ligados ao ativo (recibos e direitos, ADR 0029: HGLG13 e
    HGLG14 no HGLG11), com a quantidade de recibos que a pessoa tinha (ADR 0030)."""
    if groups is None:
        return []
    found = income_groups(groups, user_id, income_repo.codes(user_id) | {code})
    others = sorted(other for other, parent in found.items() if parent == code and other != code)
    events: list[tuple[uuid.UUID, str, IncomeEvent]] = []
    for row in income_repo.list_rows(user_id, tickers=others) if others else ():
        origin = "auto" if row.origin == "auto" else "import" if row.import_id else "manual"
        events.append((row.id, origin, to_income_event(row)))
    if not events:
        return []
    conversions = [
        Conversion(entry.event_date, entry.ticker, entry.quantity)
        for _, entry in ledger
        if isinstance(entry, CorporateEvent) and entry.kind is CorporateEventKind.SUBSCRIPTION
    ]
    held = rights_held_at(
        ledger_repo.list_rights_for_tax(user_id),
        conversions,
        [(event.ticker, event.ex_date or event.pay_date) for _, _, event in events],
    )
    rows: list[HistoryRow] = []
    for row_id, origin, event in sorted(events, key=lambda item: item[2].pay_date):
        day = event.ex_date or event.pay_date
        sources[str(row_id)] = (row_id, origin)
        rows.append(
            HistoryRow(
                event.pay_date,
                StepKind.INCOME,
                str(row_id),
                event.quantity if event.quantity is not None else Decimal(0),
                held.get((event.ticker, day), Decimal(0)),
                unit_price=None
                if event.per_share is None
                else Money(event.per_share, event.amount.currency),
                amount=event.amount,
                income_kind=event.kind.value,
                held_on=day,
                code=event.ticker,
            )
        )
    return rows
