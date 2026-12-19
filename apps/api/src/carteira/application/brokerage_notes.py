"""Notas de corretagem: ler o PDF, mostrar o que casa com os lançamentos, gravar as taxas e
desfazer (plano 2026-12-04, parte 2; ADR 0017).

- O PDF não é guardado: ficam o número, as datas, os totais e o SHA-256 do arquivo.
- Só os lançamentos mudam: a parte das taxas de cada operação (caso `custos-001`) e, quando
  o lançamento veio na data de liquidação, o pregão da nota. Posições, preço médio e imposto
  são derivados deles. O valor anterior fica guardado para desfazer.
- Aplicar de novo a mesma nota substitui o que ela tinha gravado (nunca soma duas vezes).
- A prévia e a gravação casam as linhas do mesmo jeito; a escolha da pessoa só vale entre
  os lançamentos que o casamento ofereceu.
- Vários PDFs de uma vez são casados juntos (dois arquivos nunca pegam o mesmo lançamento),
  com um prazo para o envio inteiro; um arquivo que não abre não impede os outros.
"""

import hashlib
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.sinacor.parser import NotesResult, parse_notes
from carteira.adapters.connectors.sinacor.pdf import (
    TIMEOUT_SECONDS,
    PdfTimeoutError,
    extract_text,
)
from carteira.adapters.persistence.models import BrokerageNoteFeeRow, BrokerageNoteRow, TradeRow
from carteira.adapters.persistence.repositories import BrokerageNoteRepository
from carteira.application.dedupe import normalized
from carteira.application.imports import Repositories, safe_file_name
from carteira.application.limits import require_room
from carteira.application.revalidate import ledger_of_tickers, revalidate
from carteira.domain.brokerage import (
    BrokerageNote,
    Known,
    Match,
    MatchStatus,
    NoteTrade,
    apportion,
    apportion_withholding,
    earlier_picks,
    match_trades,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import LedgerEntry, TradeSide
from carteira.domain.portfolio.position import build_portfolio

MAX_NOTES_PER_USER = 5_000
MAX_ASSIGNMENTS = 2_000
MAX_NOTES_PER_UPLOAD = 200  # o envio inteiro: casar e conferir datas custa por nota
MAX_TRADES_PER_UPLOAD = 2_000
# A web repassa o pedido por até 90 s (`proxyTimeout` no next.config.ts); o Cloudflare
# Tunnel corta em 100 s. Num PDF comum, uns 0,3 s cada: 100 arquivos cabem.
BATCH_SECONDS = 80.0
# Com menos que isso sobrando, o arquivo nem abre: o corte seria do envio, não do PDF.
MIN_FILE_SECONDS = 5.0
_STALE = "As escolhas não batem com a nota ou com os lançamentos. Leia a nota de novo."


class EmptyNoteError(DomainError):
    """O PDF não trouxe nenhuma nota de negociação."""


class BatchTimeError(DomainError):
    """O prazo do envio acabou antes de este arquivo ser lido."""


def batch_late() -> BatchTimeError:
    return BatchTimeError(
        "Acabou o tempo do envio antes deste arquivo. Envie-o de novo, com menos arquivos juntos."
    )


def file_timeout(left: float, *, several: bool) -> float | None:
    """O prazo de um arquivo do envio; `None` quando não sobra tempo para abri-lo."""
    if not several:
        return TIMEOUT_SECONDS
    if left < MIN_FILE_SECONDS:
        return None
    return min(left, TIMEOUT_SECONDS)


def blamed(problem: DomainError, timeout: float) -> DomainError:
    """Leitura cortada por um prazo menor que o do primeiro arquivo: quem acabou foi o envio."""
    if isinstance(problem, PdfTimeoutError) and timeout < min(BATCH_SECONDS, TIMEOUT_SECONDS):
        return batch_late()
    return problem


class TooManyNotesError(DomainError):
    """Notas ou negócios demais num envio só."""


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
class FileRead:
    """O que saiu de um PDF do envio: as notas, ou o motivo de não ter saído nada."""

    result: NotesResult | None
    problem: DomainError | None = None


@dataclass(frozen=True, slots=True)
class NoteFile:
    name: str
    sha256: str
    result: NotesResult


@dataclass(frozen=True, slots=True)
class PlannedLine:
    trade: NoteTrade
    fee: Decimal
    match: Match
    previous: str | None  # nota já aplicada: o lançamento que esta linha ambígua tinha
    withheld: Decimal | None  # só na venda: a parte dela no IRRF da nota


@dataclass(frozen=True, slots=True)
class _Share:
    """O que as linhas escolhidas levam a um lançamento."""

    fee: Decimal
    withheld: Decimal | None


@dataclass(frozen=True, slots=True)
class PlannedNote:
    key: str
    note: BrokerageNote
    applied: bool  # já aplicada nesta carteira: aplicar de novo substitui
    lines: tuple[PlannedLine, ...]
    source: int  # posição do arquivo de onde ela veio


@dataclass(frozen=True, slots=True)
class Preview:
    notes: tuple[PlannedNote, ...]
    candidates: tuple[TradeRow, ...]  # os lançamentos citados nas linhas
    errors: tuple[tuple[int, ParseError], ...]  # (posição do arquivo, erro)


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


def read_notes(content: bytes, password: str, *, timeout: float = TIMEOUT_SECONDS) -> NotesResult:
    result = parse_notes(extract_text(content, password, timeout=timeout))
    if not result.notes:
        reason = result.errors[0].message if result.errors else "Nenhuma folha com negócios."
        raise EmptyNoteError(
            f"Nenhuma nota de negociação foi lida. {reason} "
            "Notas de aluguel têm tela própria: Aluguel de ações."
        )
    return result


def read_files(
    contents: Sequence[bytes], password: str, *, clock: Callable[[], float] = time.monotonic
) -> list[FileRead]:
    """Lê um PDF por vez. Num envio de vários, o que passar de `BATCH_SECONDS` fica sem ler."""
    several = len(contents) > 1
    started = clock()
    found: list[FileRead] = []
    for content in contents:
        timeout = file_timeout(BATCH_SECONDS - (clock() - started), several=several)
        if timeout is None:
            found.append(FileRead(None, batch_late()))
            continue
        try:
            found.append(FileRead(read_notes(content, password, timeout=timeout)))
        except DomainError as exc:
            found.append(FileRead(None, blamed(exc, timeout)))
    return found


def note_key(note: BrokerageNote) -> str:
    """Identidade da nota: número, pregão e os negócios (a mesma nota em outro PDF)."""
    lines = sorted(
        f"{t.side}:{t.title}:{normalized(t.quantity)}:{normalized(t.price)}" for t in note.trades
    )
    raw = "\x1f".join([note.number, note.trade_date.isoformat(), *lines])
    return hashlib.sha256(raw.encode()).hexdigest()


type _Sourced = tuple[str, BrokerageNote, int]  # chave, nota, posição do arquivo


def _unique(results: Sequence[NotesResult]) -> tuple[list[_Sourced], list[tuple[int, ParseError]]]:
    """As notas do envio, sem repetir, da mais antiga para a mais nova."""
    seen: dict[str, _Sourced] = {}
    problems: list[tuple[int, ParseError]] = []
    for source, result in enumerate(results):
        problems += [(source, error) for error in result.errors]
        for note in result.notes:
            key = note_key(note)
            first = seen.get(key)
            if first is None:
                seen[key] = (key, note, source)
                continue
            where = "no arquivo" if first[2] == source else ": já veio em outro arquivo"
            gap = "" if where.startswith(":") else " "
            message = f"A nota {note.number} está repetida{gap}{where}."
            problems.append((source, ParseError(0, message)))
    trades = sum(len(note.trades) for _, note, _ in seen.values())
    if len(seen) > MAX_NOTES_PER_UPLOAD or trades > MAX_TRADES_PER_UPLOAD:
        raise TooManyNotesError(
            f"Notas demais num envio só (até {MAX_NOTES_PER_UPLOAD} notas e "
            f"{MAX_TRADES_PER_UPLOAD} negócios). Envie em partes."
        )
    return sorted(seen.values(), key=lambda item: item[1].trade_date), problems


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
    notes: Sequence[_Sourced],
) -> tuple[list[PlannedNote], Sequence[TradeRow]]:
    """O lançamento de cada linha. Um lançamento com taxas de outra nota fica de fora, e o
    que uma nota do envio pegou não é oferecido à seguinte."""
    days = {day for _, note, _ in notes for day in (note.trade_date, note.settlement_date)}
    rows = repos.ledger.trade_rows_on(user_id, days)
    saved = _saved_by_day(rows)
    noted = {fee.trade_id: fee.note_id for fee in notes_repo.fees(user_id)}
    changed = _changed_by(noted)
    aliases = repos.aliases.mapping(user_id)
    used: set[uuid.UUID] = set()
    planned: list[PlannedNote] = []
    for key, note, source in notes:
        existing = notes_repo.find_by_key(user_id, key)
        own = existing.id if existing is not None else None
        on_days = [
            (trade_id, item)
            for day in sorted({note.trade_date, note.settlement_date})
            for trade_id, item in saved.get(day, ())
        ]
        known = [item for _, item in on_days]
        # Os que outra nota (deste envio ou já aplicada) pegou: não casam, mas dão o motivo.
        taken = {
            item.key
            for trade_id, item in on_days
            if trade_id in used or noted.get(trade_id, own) != own
        }
        lines = [replace(t, ticker=aliases.get(t.ticker or "", t.ticker)) for t in note.trades]
        matches = match_trades(lines, known, note.trade_date, note.settlement_date, taken)
        used |= {uuid.UUID(m.keys[0]) for m in matches if m.status is MatchStatus.MATCHED}
        shares = apportion(note.trades, note.costs)
        picks = earlier_picks(matches, changed.get(own, ()))
        found = tuple(
            map(PlannedLine, note.trades, shares, matches, picks, apportion_withholding(note))
        )
        planned.append(PlannedNote(key, note, existing is not None, found, source))
    return planned, rows


def preview(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    results: Sequence[NotesResult],
) -> Preview:
    notes, problems = _unique(results)
    planned, rows = _plan(repos, notes_repo, user_id, notes)
    cited = {key for note in planned for line in note.lines for key in line.match.keys}
    candidates = tuple(row for row in rows if str(row.id) in cited)
    return Preview(tuple(planned), candidates, tuple(problems))


def _resolve(
    planned: Sequence[PlannedNote], assignments: Sequence[Assignment]
) -> dict[str, dict[uuid.UUID, _Share]]:
    """Nota → lançamento → taxas e IRRF, conferindo cada escolha contra o casamento."""
    lines = {(p.key, i): line for p in planned for i, line in enumerate(p.lines)}
    matched: dict[str, set[tuple[str, int]]] = {}  # lançamento → as linhas que casaram nele
    for spot, found in lines.items():
        if found.match.status is MatchStatus.MATCHED:
            matched.setdefault(found.match.keys[0], set()).add(spot)
    picked: dict[uuid.UUID, set[tuple[str, int]]] = {}
    seen: set[tuple[str, int]] = set()
    fees: dict[str, dict[uuid.UUID, _Share]] = {}
    for choice in assignments:
        spot = (choice.note, choice.line)
        line = lines.get(spot)
        if line is None or spot in seen or str(choice.trade_id) not in line.match.keys:
            raise NoteChoiceError(_STALE)
        seen.add(spot)
        picked.setdefault(choice.trade_id, set()).add(spot)
        note = fees.setdefault(choice.note, {})
        had = note.get(choice.trade_id, _Share(Decimal(0), None))
        held = had.withheld
        if line.withheld is not None:
            held = line.withheld + (held or Decimal(0))
        note[choice.trade_id] = _Share(had.fee + line.fee, held)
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
    share: _Share,
) -> _DateChange:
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
        applied_fees=share.fee,
        withheld=share.withheld,
        previous_date=before[0],
        applied_date=day,
        previous_is_settlement=before[1],
    )
    notes_repo.add_fee(record)
    trade.fees = share.fee
    trade.trade_date = day
    trade.is_settlement_date = before[1] and not settled
    return _DateChange(trade, *before, record)


def _consistent(entries: Sequence[LedgerEntry]) -> bool:
    try:
        build_portfolio(entries)
    except DomainError:
        return False
    return True


def _flip(change: _DateChange) -> _DateChange:
    """Troca a data do lançamento pela outra guardada na mudança (e vice-versa)."""
    now = (change.row.trade_date, change.row.is_settlement_date)
    change.row.trade_date = change.day
    change.row.is_settlement_date = change.is_settlement
    if change.record is not None:
        change.record.applied_date = change.day
    return replace(change, day=now[0], is_settlement=now[1])


def _try(
    repos: Repositories, user_id: uuid.UUID, ticker: str, waiting: Sequence[_DateChange]
) -> bool:
    """Passa estas datas para as novas, se o ativo continuar fechando."""
    moved = [_flip(change) for change in waiting]
    if _consistent(repos.ledger.list_ledger_of(user_id, ticker)):
        return True
    for change in moved:
        _flip(change)
    return False


def _move(
    repos: Repositories, user_id: uuid.UUID, ticker: str, waiting: list[_DateChange]
) -> list[_DateChange]:
    """As datas de um ativo: todas juntas ou, se não fecham, dia a dia do mais antigo."""
    if _try(repos, user_id, ticker, waiting):
        return waiting
    kept: list[_DateChange] = []
    for day in sorted({change.day for change in waiting}):
        group = [change for change in waiting if change.day == day]
        if _try(repos, user_id, ticker, group):
            kept += group
    return kept


def _validate(
    repos: Repositories, user_id: uuid.UUID, changes: Sequence[_DateChange]
) -> list[_DateChange]:
    """Revalida o histórico e devolve as mudanças de data que ficaram. Cada mudança guarda a
    data de antes do pedido. Quando o conjunto não fecha (ex.: uma venda passaria para antes
    da compra, que ainda está na liquidação), tudo volta e entra ativo a ativo."""
    touched = {change.row.ticker for change in changes}
    if _consistent(ledger_of_tickers(repos.ledger, user_id, touched)):
        return list(changes)
    waiting = [_flip(change) for change in changes]  # tudo como antes do pedido
    revalidate(repos.ledger, user_id, touched)  # assim tem de fechar
    tickers: dict[str, list[_DateChange]] = {}
    for change in waiting:
        tickers.setdefault(change.row.ticker, []).append(change)
    kept: list[_DateChange] = []
    for ticker, mine in sorted(tickers.items()):
        kept += _move(repos, user_id, ticker, mine)
    return kept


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
    files: Sequence[NoteFile],
    *,
    assignments: Sequence[Assignment],
) -> Applied:
    notes, _ = _unique([file.result for file in files])
    wanted = {choice.note for choice in assignments}
    if not assignments:
        raise NoteChoiceError("Escolha pelo menos uma linha para aplicar.")
    if len(assignments) > MAX_ASSIGNMENTS or not wanted <= {key for key, _, _ in notes}:
        raise NoteChoiceError(_STALE)
    repos.ledger.lock_user(user_id)
    # Casa o envio inteiro, como a prévia: o lançamento que casa com uma nota não escolhida
    # continua reservado a ela.
    everything, _rows = _plan(repos, notes_repo, user_id, notes)
    planned = [item for item in everything if item.key in wanted]
    fees = _resolve(planned, assignments)
    # Lançamento → mudança de data com o estado de antes do pedido (para onde voltar).
    touched: dict[uuid.UUID, _DateChange] = {}
    for item in planned:
        existing = notes_repo.find_by_key(user_id, item.key)
        if existing is not None:
            _, _, back = _revert(repos, notes_repo, user_id, existing.id)
            touched.update({change.row.id: change for change in back})
    require_room(notes_repo.count(user_id), len(planned), MAX_NOTES_PER_USER)
    written = 0
    names = [safe_file_name(file.name) for file in files]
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
                file_name=names[item.source],
                file_sha256=files[item.source].sha256,
                dedupe_key=item.key,
            )
        )
        for trade_id, share in fees[item.key].items():
            trade = repos.ledger.get_trade(user_id, trade_id)
            if trade is None:
                raise NoteChoiceError(_STALE)
            change = _write(notes_repo, row, trade, share=share)
            origin = touched.get(trade.id)
            if origin is not None:
                change = replace(change, day=origin.day, is_settlement=origin.is_settlement)
            touched[trade.id] = change
            written += 1
    changes = [change for change in touched.values() if change.row.trade_date != change.day]
    kept = _validate(repos, user_id, changes)
    redated = sum(1 for change in kept if change.record is not None)
    label = names[0] if len(names) == 1 else f"{len(names)} arquivos"
    repos.audit.record(
        user_id,
        "brokerage_note.applied",
        f"{label}: {len(planned)} nota(s), {written} item(ns)",
    )
    return Applied(len(planned), written, redated, len(kept) < len(changes))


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
    returned = len(_validate(repos, user_id, changes))
    repos.audit.record(user_id, "brokerage_note.deleted", f"{file_name}: {restored} item(ns)")
    return Undone(restored, kept, returned < len(changes))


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
