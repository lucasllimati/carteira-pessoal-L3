"""Notas de corretagem: ler o PDF, mostrar o que casa com os lançamentos, gravar as taxas e
desfazer (plano 2026-12-04, parte 2; ADR 0017).

- O PDF não é guardado: ficam o número, as datas, os totais e o SHA-256 do arquivo.
- Só os lançamentos mudam: a parte das taxas de cada operação (caso `custos-001`) e, quando
  o lançamento veio na data de liquidação, o pregão da nota. Posições, preço médio e imposto
  são derivados deles. O valor anterior fica guardado para desfazer.
- Aplicar de novo a mesma nota substitui o que ela tinha gravado (nunca soma duas vezes).
- A prévia e a gravação casam as linhas do mesmo jeito; a escolha da pessoa só vale entre
  os lançamentos que o casamento ofereceu.
"""

import hashlib
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.sinacor.parser import NotesResult, parse_notes
from carteira.adapters.connectors.sinacor.pdf import extract_text
from carteira.adapters.persistence.models import BrokerageNoteFeeRow, BrokerageNoteRow, TradeRow
from carteira.adapters.persistence.repositories import BrokerageNoteRepository
from carteira.application.dedupe import normalized
from carteira.application.imports import Repositories, safe_file_name
from carteira.application.limits import require_room
from carteira.domain.brokerage import (
    BrokerageNote,
    Known,
    Match,
    MatchStatus,
    NoteTrade,
    apportion,
    earlier_picks,
    match_trades,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import TradeSide
from carteira.domain.portfolio.position import build_portfolio

MAX_NOTES_PER_USER = 5_000
MAX_ASSIGNMENTS = 2_000
_STALE = "As escolhas não batem com a nota ou com os lançamentos. Leia a nota de novo."


class EmptyNoteError(DomainError):
    """O PDF não trouxe nenhuma nota de negociação."""


class NoteChoiceError(DomainError):
    """Escolha que a nota e os lançamentos não permitem."""


class NoteNotFoundError(DomainError):
    """Nota inexistente, de outra pessoa ou de outra carteira."""


@dataclass(frozen=True, slots=True)
class Assignment:
    """A pessoa manda as taxas da linha `line` da nota `note` para o lançamento `trade_id`."""

    note: str
    line: int
    trade_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class PlannedLine:
    trade: NoteTrade
    fee: Decimal
    match: Match
    previous: str | None  # nota já aplicada: o lançamento que esta linha ambígua tinha


@dataclass(frozen=True, slots=True)
class PlannedNote:
    key: str
    note: BrokerageNote
    applied: bool  # já aplicada nesta carteira: aplicar de novo substitui
    lines: tuple[PlannedLine, ...]


@dataclass(frozen=True, slots=True)
class Preview:
    notes: tuple[PlannedNote, ...]
    candidates: tuple[TradeRow, ...]  # os lançamentos citados nas linhas
    errors: tuple[ParseError, ...]


@dataclass(frozen=True, slots=True)
class Applied:
    notes: int
    trades: int
    redated: int  # lançamentos que passaram da liquidação para o pregão
    dates_kept: bool  # o pregão deixaria o histórico inconsistente: só as taxas entraram


@dataclass(frozen=True, slots=True)
class Undone:
    restored: int
    kept: int  # a pessoa mudou a taxa depois: ficou a dela
    dates_kept: bool


@dataclass(frozen=True, slots=True)
class _DateChange:
    row: TradeRow
    day: date  # a data a que voltar se a nova deixar o histórico inconsistente
    is_settlement: bool
    record: BrokerageNoteFeeRow | None = None


def read_notes(content: bytes, password: str) -> NotesResult:
    result = parse_notes(extract_text(content, password))
    if not result.notes:
        reason = result.errors[0].message if result.errors else "Nenhuma folha com negócios."
        raise EmptyNoteError(
            f"Nenhuma nota de negociação foi lida. {reason} "
            "Notas de empréstimo (aluguel) ainda não são lidas aqui."
        )
    return result


def note_key(note: BrokerageNote) -> str:
    """Identidade da nota: número, pregão e os negócios (a mesma nota em outro PDF)."""
    lines = sorted(
        f"{t.side}:{t.title}:{normalized(t.quantity)}:{normalized(t.price)}" for t in note.trades
    )
    raw = "\x1f".join([note.number, note.trade_date.isoformat(), *lines])
    return hashlib.sha256(raw.encode()).hexdigest()


def _unique(result: NotesResult) -> tuple[list[tuple[str, BrokerageNote]], list[ParseError]]:
    seen: dict[str, BrokerageNote] = {}
    repeated: list[ParseError] = []
    for note in result.notes:
        key = note_key(note)
        if key in seen:
            repeated.append(ParseError(0, f"A nota {note.number} está repetida no arquivo."))
        else:
            seen[key] = note
    return list(seen.items()), repeated


def _known(row: TradeRow) -> Known:
    side = TradeSide(row.side)
    return Known(
        str(row.id),
        row.trade_date,
        row.ticker,
        side,
        row.quantity,
        row.unit_price,
        row.is_settlement_date,
    )


def _saved_by_day(rows: Sequence[TradeRow]) -> dict[date, list[tuple[uuid.UUID, Known]]]:
    found: dict[date, list[tuple[uuid.UUID, Known]]] = {}
    for row in rows:
        found.setdefault(row.trade_date, []).append((row.id, _known(row)))
    return found


def _changed_by(noted: Mapping[uuid.UUID, uuid.UUID]) -> dict[uuid.UUID | None, list[str]]:
    """Os lançamentos que cada nota já aplicada mudou."""
    found: dict[uuid.UUID | None, list[str]] = {}
    for trade_id, note_id in noted.items():
        found.setdefault(note_id, []).append(str(trade_id))
    return found


def _plan(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    notes: Sequence[tuple[str, BrokerageNote]],
) -> tuple[list[PlannedNote], Sequence[TradeRow]]:
    """O lançamento de cada linha. Um lançamento com taxas de outra nota fica de fora, e o
    que uma nota do arquivo pegou não é oferecido à seguinte."""
    days = {day for _, note in notes for day in (note.trade_date, note.settlement_date)}
    rows = repos.ledger.trade_rows_on(user_id, days)
    saved = _saved_by_day(rows)
    noted = {fee.trade_id: fee.note_id for fee in notes_repo.fees(user_id)}
    changed = _changed_by(noted)
    aliases = repos.aliases.mapping(user_id)
    used: set[uuid.UUID] = set()
    planned: list[PlannedNote] = []
    for key, note in notes:
        existing = notes_repo.find_by_key(user_id, key)
        own = existing.id if existing is not None else None
        known = [
            item
            for day in sorted({note.trade_date, note.settlement_date})
            for trade_id, item in saved.get(day, ())
            if trade_id not in used and noted.get(trade_id, own) == own
        ]
        lines = [replace(t, ticker=aliases.get(t.ticker or "", t.ticker)) for t in note.trades]
        matches = match_trades(lines, known, note.trade_date, note.settlement_date)
        used |= {uuid.UUID(m.keys[0]) for m in matches if m.status is MatchStatus.MATCHED}
        shares = apportion(note.trades, note.costs)
        picks = earlier_picks(matches, changed.get(own, ()))
        found = tuple(map(PlannedLine, note.trades, shares, matches, picks))
        planned.append(PlannedNote(key, note, existing is not None, found))
    return planned, rows


def preview(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    result: NotesResult,
) -> Preview:
    notes, repeated = _unique(result)
    planned, rows = _plan(repos, notes_repo, user_id, notes)
    cited = {key for note in planned for line in note.lines for key in line.match.keys}
    candidates = tuple(row for row in rows if str(row.id) in cited)
    return Preview(tuple(planned), candidates, (*result.errors, *repeated))


def _resolve(
    planned: Sequence[PlannedNote], assignments: Sequence[Assignment]
) -> dict[str, dict[uuid.UUID, Decimal]]:
    """Nota → lançamento → taxas, conferindo cada escolha contra o casamento."""
    lines = {(p.key, i): line for p in planned for i, line in enumerate(p.lines)}
    matched: dict[str, set[tuple[str, int]]] = {}  # lançamento → as linhas que casaram nele
    for spot, found in lines.items():
        if found.match.status is MatchStatus.MATCHED:
            matched.setdefault(found.match.keys[0], set()).add(spot)
    picked: dict[uuid.UUID, set[tuple[str, int]]] = {}
    seen: set[tuple[str, int]] = set()
    fees: dict[str, dict[uuid.UUID, Decimal]] = {}
    for choice in assignments:
        spot = (choice.note, choice.line)
        line = lines.get(spot)
        if line is None or spot in seen or str(choice.trade_id) not in line.match.keys:
            raise NoteChoiceError(_STALE)
        seen.add(spot)
        picked.setdefault(choice.trade_id, set()).add(spot)
        note = fees.setdefault(choice.note, {})
        note[choice.trade_id] = note.get(choice.trade_id, Decimal(0)) + line.fee
    for trade_id, spots in picked.items():
        group = matched.get(str(trade_id), set())
        if len(group) > 1 and spots != group:
            raise NoteChoiceError("Linhas que a B3 juntou num lançamento só vão juntas.")
        if len(group) <= 1 and len(spots) > 1:
            raise NoteChoiceError("O mesmo lançamento foi escolhido para duas linhas.")
    return fees


def _write(
    notes_repo: BrokerageNoteRepository,
    note: BrokerageNoteRow,
    trade: TradeRow,
    *,
    fee: Decimal,
) -> _DateChange | None:
    """Grava a taxa (e o pregão) num lançamento, guardando o que havia antes."""
    # O que veio na data de liquidação passa para o pregão; data que a pessoa corrigiu fica.
    settled = trade.is_settlement_date and trade.edited_at is None
    day = note.trade_date if settled else trade.trade_date
    before = (trade.trade_date, trade.is_settlement_date)
    record = BrokerageNoteFeeRow(
        user_id=note.user_id,
        note_id=note.id,
        trade_id=trade.id,
        previous_fees=trade.fees,
        applied_fees=fee,
        previous_date=before[0],
        applied_date=day,
        previous_is_settlement=before[1],
    )
    notes_repo.add_fee(record)
    trade.fees = fee
    trade.trade_date = day
    trade.is_settlement_date = before[1] and not settled
    return _DateChange(trade, *before, record) if day != before[0] else None


def _validate(repos: Repositories, user_id: uuid.UUID, changes: Sequence[_DateChange]) -> bool:
    """Revalida o histórico. `False` se as datas novas precisaram voltar atrás (ex.: uma
    venda passaria para antes da compra, que ainda está na data de liquidação)."""
    try:
        build_portfolio(repos.ledger.list_ledger(user_id))
    except DomainError:
        if not changes:
            raise
    else:
        return True
    for change in changes:
        change.row.trade_date = change.day
        change.row.is_settlement_date = change.is_settlement
        if change.record is not None:
            change.record.applied_date = change.day
    build_portfolio(repos.ledger.list_ledger(user_id))
    return False


def _revert(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    note_id: uuid.UUID,
) -> tuple[int, int, list[_DateChange]]:
    """Tira da carteira o que a nota gravou e apaga o registro dela."""
    restored = kept = 0
    changes: list[_DateChange] = []
    for record in notes_repo.fees_of(user_id, note_id):
        trade = repos.ledger.get_trade(user_id, record.trade_id)
        if trade is None:
            continue
        if trade.fees == record.applied_fees:
            trade.fees = record.previous_fees
            restored += 1
        else:
            kept += 1
        if trade.edited_at is None and trade.trade_date == record.applied_date:
            if record.applied_date != record.previous_date:
                changes.append(_DateChange(trade, trade.trade_date, trade.is_settlement_date))
            trade.trade_date = record.previous_date
            trade.is_settlement_date = record.previous_is_settlement
    notes_repo.delete(user_id, note_id)
    return restored, kept, changes


def apply_notes(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    result: NotesResult,
    *,
    file_name: str,
    file_sha256: str,
    assignments: Sequence[Assignment],
) -> Applied:
    notes, _ = _unique(result)
    wanted = {choice.note for choice in assignments}
    if not assignments:
        raise NoteChoiceError("Escolha pelo menos uma linha para aplicar.")
    if len(assignments) > MAX_ASSIGNMENTS or not wanted <= {key for key, _ in notes}:
        raise NoteChoiceError(_STALE)
    repos.ledger.lock_user(user_id)
    # Casa o arquivo inteiro, como a prévia: o lançamento que casa com uma nota não escolhida
    # continua reservado a ela.
    everything, _rows = _plan(repos, notes_repo, user_id, notes)
    planned = [item for item in everything if item.key in wanted]
    fees = _resolve(planned, assignments)
    for item in planned:
        existing = notes_repo.find_by_key(user_id, item.key)
        if existing is not None:
            _revert(repos, notes_repo, user_id, existing.id)
    require_room(notes_repo.count(user_id), len(planned), MAX_NOTES_PER_USER)
    changes: list[_DateChange] = []
    written = 0
    safe_name = safe_file_name(file_name)
    for item in planned:
        note = item.note
        row = notes_repo.add(
            BrokerageNoteRow(
                user_id=user_id,
                number=note.number,
                trade_date=note.trade_date,
                settlement_date=note.settlement_date,
                costs=note.costs,
                withheld=note.withheld,
                file_name=safe_name,
                file_sha256=file_sha256,
                dedupe_key=item.key,
            )
        )
        for trade_id, fee in fees[item.key].items():
            trade = repos.ledger.get_trade(user_id, trade_id)
            if trade is None:
                raise NoteChoiceError(_STALE)
            change = _write(notes_repo, row, trade, fee=fee)
            changes += [change] if change else []
            written += 1
    dated = _validate(repos, user_id, changes)
    repos.audit.record(
        user_id,
        "brokerage_note.applied",
        f"{safe_name}: {len(planned)} nota(s), {written} item(ns)",
    )
    return Applied(len(planned), written, len(changes) if dated else 0, not dated)


def undo_note(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    note_id: uuid.UUID,
) -> Undone:
    repos.ledger.lock_user(user_id)
    row = notes_repo.get(user_id, note_id)
    if row is None:
        raise NoteNotFoundError("Nota não encontrada.")
    file_name = row.file_name
    restored, kept, changes = _revert(repos, notes_repo, user_id, note_id)
    dated = _validate(repos, user_id, changes)
    repos.audit.record(user_id, "brokerage_note.deleted", f"{file_name}: {restored} item(ns)")
    return Undone(restored, kept, not dated)


def note_summaries(
    notes_repo: BrokerageNoteRepository, user_id: uuid.UUID
) -> list[tuple[BrokerageNoteRow, int]]:
    return notes_repo.list_notes(user_id)


def fees_by_note(
    notes_repo: BrokerageNoteRepository, user_id: uuid.UUID
) -> Mapping[uuid.UUID, list[BrokerageNoteFeeRow]]:
    """Para a exportação: o que cada nota mudou."""
    found: dict[uuid.UUID, list[BrokerageNoteFeeRow]] = {}
    for record in notes_repo.fees(user_id):
        found.setdefault(record.note_id, []).append(record)
    return found
