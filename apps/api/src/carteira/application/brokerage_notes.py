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
- Linha sem lançamento pode virar um lançamento novo, com o código que a pessoa confirma
  (ADR 0028): data do pregão, quantidade, preço, a parte das taxas e do IRRF. Desfazer a
  nota apaga o que ela criou (se ninguém mudou depois). O código dado a um título sem
  código ("TAURUS ARMAS PN N2") fica lembrado para as próximas notas da pessoa.
- Linha com outra quantidade ou preço que um lançamento perto: a pessoa pode ligá-la a ele à
  mão (leva as taxas) e, se pedir, corrigi-lo com a quantidade e o preço da nota. Desfazer
  volta os valores de antes, se ninguém os mudou depois.
"""

import hashlib
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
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
from carteira.application.dedupe import first_free_key, normalized, trade_fields
from carteira.application.imports import Repositories, safe_file_name
from carteira.application.limits import MAX_TRADES_PER_USER, check_trade_ranges, require_room
from carteira.application.revalidate import ledger_of_tickers, revalidate
from carteira.core import plural
from carteira.domain.brokerage import (
    NEAR_DAYS,
    BrokerageNote,
    Known,
    Match,
    MatchStatus,
    MissingReason,
    NoteTrade,
    apportion,
    apportion_withholding,
    earlier_picks,
    match_trades,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import LedgerEntry, Trade, TradeSide, normalize_ticker
from carteira.domain.money import Currency, Money
from carteira.domain.note_titles import Suggester, title_key
from carteira.domain.portfolio.position import build_portfolio

MAX_NOTES_PER_USER = 5_000
MAX_NOTE_TITLES_PER_USER = 5_000  # títulos lembrados (nome → código)
MAX_ASSIGNMENTS = 2_000
MAX_NOTES_PER_UPLOAD = 200  # o envio inteiro: casar e conferir datas custa por nota
MAX_TRADES_PER_UPLOAD = 2_000
# A web repassa o pedido por até 90 s (`proxyTimeout` no next.config.ts); o Cloudflare
# Tunnel corta em 100 s. Num PDF comum, uns 0,3 s cada: 100 arquivos cabem.
BATCH_SECONDS = 80.0
# Com menos que isso sobrando, o arquivo nem abre: o corte seria do envio, não do PDF.
MIN_FILE_SECONDS = 5.0
_STALE = "As escolhas não batem com a nota ou com os lançamentos. Leia a nota de novo."
_RIGHTS = (
    "Direito ou recibo de subscrição ainda não dá para lançar: a carteira não guarda essa "
    "posição. Deixe a linha de fora; a nota entra sem ela e fica marcada como pendente."
)
_NO_CODE = (
    "Para usar a quantidade e o preço da nota, a linha precisa do código do ativo igual ao do "
    "lançamento. Sem isso, leve só as taxas e corrija o lançamento em Compras e vendas."
)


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
    """A pessoa manda as taxas da linha `line` da nota `note` para o lançamento `trade_id`
    ou, com `ticker` (e sem `trade_id`), cria o lançamento da linha (ADR 0028)."""

    note: str
    line: int
    trade_id: uuid.UUID | None = None
    ticker: str | None = None
    adjust: bool = False  # o lançamento passa a ter a quantidade e o preço da linha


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
    suggested: str | None = None  # código provável, para lançar pela nota


@dataclass(frozen=True, slots=True)
class _Share:
    """O que as linhas escolhidas levam a um lançamento."""

    fee: Decimal
    withheld: Decimal | None
    # A quantidade e o preço da linha, quando uma linha só foi para o lançamento; `adjust`:
    # a pessoa pediu esses valores no lançamento.
    target: tuple[Decimal, Decimal] | None = None
    adjust: bool = False
    ticker: str | None = None  # o código da linha (da nota ou lembrado), para corrigir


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
    trades: int  # lançamentos que receberam taxas (inclui os criados)
    redated: int  # lançamentos que passaram da liquidação para o pregão
    dates_kept: bool  # o pregão deixaria o histórico inconsistente: só as taxas entraram
    created: int = 0  # lançamentos criados pela nota
    adjusted: int = 0  # lançamentos corrigidos com a quantidade e o preço da nota


@dataclass(frozen=True, slots=True)
class Undone:
    restored: int
    kept: int  # a pessoa mudou a taxa depois: ficou a dela
    dates_kept: bool
    removed: int = 0  # lançamentos criados pela nota e apagados com ela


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


def _window(note: BrokerageNote) -> list[date]:
    """Os dias em que um lançamento pode casar com a nota: do pregão à liquidação, com a
    folga de `NEAR_DAYS` dos dois lados."""
    start = note.trade_date - timedelta(days=NEAR_DAYS)
    end = note.settlement_date + timedelta(days=NEAR_DAYS)
    return [start + timedelta(days=n) for n in range((end - start).days + 1)]


def _named(
    trade: NoteTrade, remembered: Mapping[str, str], aliases: Mapping[str, str]
) -> NoteTrade:
    """A linha com o código da nota ou, sem ele, o que a pessoa deu antes ao título; código
    antigo vira o de hoje (ADR 0013)."""
    ticker = trade.ticker or remembered.get(title_key(trade.title))
    return replace(trade, ticker=aliases.get(ticker or "", ticker))


def _guess(
    line: NoteTrade, match: Match, suggest: Suggester | None, aliases: Mapping[str, str]
) -> str | None:
    """O código provável da linha que falta; na gravação (`suggest` nulo), nenhum."""
    if line.ticker or suggest is None or match.status is not MatchStatus.MISSING:
        return line.ticker
    found = suggest(line.title)
    return aliases.get(found, found) if found else None


def _plan(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    notes: Sequence[_Sourced],
    *,
    guessing: bool = True,
) -> tuple[list[PlannedNote], Sequence[TradeRow]]:
    """O lançamento de cada linha. Um lançamento com taxas de outra nota fica de fora, e o
    que uma nota do envio pegou não é oferecido à seguinte."""
    days = {day for _, note, _ in notes for day in _window(note)}
    rows = repos.ledger.trade_rows_on(user_id, days)
    remembered = notes_repo.title_tickers(user_id)
    suggest = Suggester(notes_repo.company_names(user_id)) if guessing else None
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
            (trade_id, item) for day in _window(note) for trade_id, item in saved.get(day, ())
        ]
        known = [item for _, item in on_days]
        # Os que outra nota (deste envio ou já aplicada) pegou: não casam, mas dão o motivo.
        taken = {
            item.key
            for trade_id, item in on_days
            if trade_id in used or noted.get(trade_id, own) != own
        }
        lines = [_named(t, remembered, aliases) for t in note.trades]
        matches = match_trades(lines, known, note.trade_date, note.settlement_date, taken)
        used |= {uuid.UUID(m.keys[0]) for m in matches if m.status is MatchStatus.MATCHED}
        shares = apportion(note.trades, note.costs)
        picks = earlier_picks(matches, changed.get(own, ()))
        guesses = [
            _guess(line, m, suggest, aliases) for line, m in zip(lines, matches, strict=True)
        ]
        found = tuple(
            map(PlannedLine, lines, shares, matches, picks, apportion_withholding(note), guesses)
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


@dataclass(frozen=True, slots=True)
class _Launch:
    """Uma linha da nota que vira lançamento novo."""

    line: int
    ticker: str
    share: _Share


@dataclass(frozen=True, slots=True)
class _Choices:
    fees: dict[str, dict[uuid.UUID, _Share]]  # nota → lançamento → taxas e IRRF
    launches: dict[str, list[_Launch]]  # nota → linhas a lançar
    picks: dict[tuple[str, int], uuid.UUID]  # (nota, linha) → lançamento escolhido


def _launch(line: PlannedLine, choice: Assignment) -> _Launch:
    """Só a linha sem nenhum candidato vira lançamento novo (a ambígua tem um igual perto)."""
    if line.match.status is not MatchStatus.MISSING or choice.ticker is None:
        raise NoteChoiceError(_STALE)
    if line.match.reason is MissingReason.RIGHTS:
        raise NoteChoiceError(_RIGHTS)
    return _Launch(choice.line, normalize_ticker(choice.ticker), _Share(line.fee, line.withheld))


def _added(had: _Share | None, line: PlannedLine, *, adjust: bool) -> _Share:
    """A parte de mais uma linha no lançamento. Os valores da linha só valem se ela for a
    única dele (linhas que a B3 juntou já somam a quantidade do lançamento)."""
    if had is None:
        target = (line.trade.quantity, line.trade.price)
        return _Share(line.fee, line.withheld, target, adjust, line.trade.ticker)
    held = had.withheld
    if line.withheld is not None:
        held = line.withheld + (held or Decimal(0))
    return _Share(had.fee + line.fee, held, None, had.adjust or adjust)


def _resolve(planned: Sequence[PlannedNote], assignments: Sequence[Assignment]) -> _Choices:
    """As escolhas conferidas contra o casamento."""
    lines = {(p.key, i): line for p in planned for i, line in enumerate(p.lines)}
    matched: dict[str, set[tuple[str, int]]] = {}  # lançamento → as linhas que casaram nele
    for spot, found in lines.items():
        if found.match.status is MatchStatus.MATCHED:
            matched.setdefault(found.match.keys[0], set()).add(spot)
    picked: dict[uuid.UUID, set[tuple[str, int]]] = {}
    seen: set[tuple[str, int]] = set()
    fees: dict[str, dict[uuid.UUID, _Share]] = {}
    launches: dict[str, list[_Launch]] = {}
    picks: dict[tuple[str, int], uuid.UUID] = {}
    for choice in assignments:
        spot = (choice.note, choice.line)
        line = lines.get(spot)
        if line is None or spot in seen:
            raise NoteChoiceError(_STALE)
        seen.add(spot)
        if choice.trade_id is None:
            launches.setdefault(choice.note, []).append(_launch(line, choice))
            continue
        if str(choice.trade_id) not in line.match.keys:
            raise NoteChoiceError(_STALE)
        if choice.adjust and line.match.status is not MatchStatus.MISSING:
            raise NoteChoiceError(_STALE)
        picks[spot] = choice.trade_id
        picked.setdefault(choice.trade_id, set()).add(spot)
        note = fees.setdefault(choice.note, {})
        note[choice.trade_id] = _added(note.get(choice.trade_id), line, adjust=choice.adjust)
    for trade_id, spots in picked.items():
        group = matched.get(str(trade_id), set())
        if len(group) > 1 and spots != group:
            raise NoteChoiceError("Linhas que a B3 juntou num lançamento só vão juntas.")
        if len(group) <= 1 and len(spots) > 1:
            raise NoteChoiceError("O mesmo lançamento foi escolhido para duas linhas.")
    return _Choices(fees, launches, picks)


def _create(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    note: BrokerageNoteRow,
    line: NoteTrade,
    launch: _Launch,
) -> str:
    """Grava o lançamento da linha, já com a taxa, e o registro para desfazer."""
    brl = Currency.BRL
    trade = Trade(
        trade_date=note.trade_date,
        ticker=launch.ticker,
        side=line.side,
        quantity=line.quantity,
        unit_price=Money(line.price, brl),
        fees=Money(launch.share.fee, brl),
    )
    check_trade_ranges([trade])
    ledger = repos.ledger
    key = first_free_key(trade_fields(trade), lambda keys: ledger.existing_keys(note.user_id, keys))
    trade_id = ledger.add_trade(note.user_id, trade, key)
    notes_repo.add_fee(
        BrokerageNoteFeeRow(
            user_id=note.user_id,
            note_id=note.id,
            trade_id=trade_id,
            previous_fees=Decimal(0),
            applied_fees=launch.share.fee,
            withheld=launch.share.withheld,
            previous_date=note.trade_date,
            applied_date=note.trade_date,
            previous_is_settlement=False,
            is_created=True,
        )
    )
    return trade.ticker


def _learned(
    tickers: Mapping[uuid.UUID, str], planned: Sequence[PlannedNote], choices: _Choices
) -> dict[str, str]:
    """Título sem código na nota → o código que a pessoa usou (lançado ou casado)."""
    found: dict[str, str] = {}
    for item in planned:
        for launch in choices.launches.get(item.key, ()):
            if item.note.trades[launch.line].ticker is None:
                found[title_key(item.note.trades[launch.line].title)] = launch.ticker
        for index, original in enumerate(item.note.trades):
            trade_id = choices.picks.get((item.key, index))
            ticker = tickers.get(trade_id) if trade_id else None
            if ticker is not None and original.ticker is None:
                found[title_key(original.title)] = ticker
    return found


def _write(
    notes_repo: BrokerageNoteRepository,
    note: BrokerageNoteRow,
    trade: TradeRow,
    *,
    share: _Share,
    adjust: bool,
) -> _DateChange:
    """Grava a taxa (e o pregão) num lançamento, guardando o que havia antes; com `adjust`,
    também a quantidade e o preço da linha."""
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
    now = (trade.quantity, trade.unit_price)
    if adjust and share.target is not None and share.target != now:
        record.previous_quantity, record.previous_price = now
        record.applied_quantity, record.applied_price = share.target
        trade.quantity, trade.unit_price = share.target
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


@dataclass(slots=True)
class _Reverted:
    restored: int = 0
    kept: int = 0
    changes: list[_DateChange] = field(default_factory=list)
    removed: list[TradeRow] = field(default_factory=list)  # criados pela nota
    # Lançamentos que voltaram à quantidade e ao preço de antes da nota.
    unadjusted: list[TradeRow] = field(default_factory=list)
    unadjusted_to: dict[uuid.UUID, tuple[Decimal, Decimal]] = field(default_factory=dict)


def _unadjust(trade: TradeRow, record: BrokerageNoteFeeRow) -> bool:
    """Volta a quantidade e o preço de antes da nota, se continuam os que ela pôs."""
    before = (record.previous_quantity, record.previous_price)
    applied = (record.applied_quantity, record.applied_price)
    if before[0] is None or before[1] is None or (trade.quantity, trade.unit_price) != applied:
        return False
    trade.quantity, trade.unit_price = before[0], before[1]
    return True


def _revert(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    note_id: uuid.UUID,
) -> _Reverted:
    """Tira da carteira o que a nota gravou e apaga o registro dela. O lançamento que ela
    criou sai, a não ser que a pessoa o tenha corrigido (aí fica, como lançado à mão)."""
    done = _Reverted()
    for record in notes_repo.fees_of(user_id, note_id):
        trade = repos.ledger.get_trade(user_id, record.trade_id)
        if trade is None:
            continue
        if record.is_created:
            untouched = (trade.fees, trade.trade_date) == (record.applied_fees, record.applied_date)
            if trade.edited_at is None and untouched:
                done.removed.append(trade)
            else:
                done.kept += 1
            continue
        if trade.fees == record.applied_fees:
            trade.fees = record.previous_fees
            done.restored += 1
        else:
            done.kept += 1
        applied = (record.applied_quantity, record.applied_price)
        if _unadjust(trade, record) and applied[0] is not None and applied[1] is not None:
            done.unadjusted.append(trade)
            done.unadjusted_to[trade.id] = (applied[0], applied[1])
        if trade.edited_at is None and trade.trade_date == record.applied_date:
            if record.applied_date != record.previous_date:
                done.changes.append(_DateChange(trade, trade.trade_date, trade.is_settlement_date))
            trade.trade_date = record.previous_date
            trade.is_settlement_date = record.previous_is_settlement
    notes_repo.delete(user_id, note_id)
    for trade in done.removed:
        repos.ledger.delete_trade(user_id, trade.id)
    return done


def _note_row(
    user_id: uuid.UUID,
    item: PlannedNote,
    name: str,
    files: Sequence[NoteFile],
    choices: _Choices,
) -> BrokerageNoteRow:
    note = item.note
    return BrokerageNoteRow(
        user_id=user_id,
        number=note.number,
        trade_date=note.trade_date,
        settlement_date=note.settlement_date,
        costs=note.costs,
        withheld=note.withheld,
        file_name=name,
        file_sha256=files[item.source].sha256,
        dedupe_key=item.key,
        **_left_out(item, choices),
    )


def _left_out(item: PlannedNote, choices: _Choices) -> dict[str, int]:
    """Quantas linhas da nota ficaram sem aplicar e quantas delas são direitos."""
    launched = {launch.line for launch in choices.launches.get(item.key, ())}
    left = [
        line
        for index, line in enumerate(item.lines)
        if (item.key, index) not in choices.picks and index not in launched
    ]
    rights = sum(1 for line in left if line.match.reason is MissingReason.RIGHTS)
    return {"left_out": len(left), "rights_left_out": rights}


def _check_adjust(trade: TradeRow, share: _Share) -> None:
    """A correção só vale com o código da linha igual ao do lançamento e valores aceitos
    num lançamento (os limites de quantidade e preço)."""
    if share.target is None or share.ticker != trade.ticker:
        raise NoteChoiceError(_NO_CODE)
    quantity, price = share.target
    brl = Currency.BRL
    check_trade_ranges(
        [
            Trade(
                trade_date=trade.trade_date,
                ticker=trade.ticker,
                side=TradeSide(trade.side),
                quantity=quantity,
                unit_price=Money(price, brl),
                fees=Money(share.fee, brl),
            )
        ]
    )


def _write_all(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    row: BrokerageNoteRow,
    shares: Mapping[uuid.UUID, _Share],
    *,
    readjust: Mapping[uuid.UUID, tuple[Decimal, Decimal]],
    touched: dict[uuid.UUID, _DateChange],
) -> list[TradeRow]:
    """Grava as taxas da nota nos lançamentos escolhidos e devolve os que foram corrigidos
    com a quantidade e o preço dela. `touched` guarda a data de antes do pedido."""
    fixed: list[TradeRow] = []
    for trade_id, share in shares.items():
        trade = repos.ledger.get_trade(row.user_id, trade_id)
        if trade is None:
            raise NoteChoiceError(_STALE)
        # Aplicar de novo refaz só a mesma correção (a linha escolhida é a de antes).
        adjust = share.adjust or (
            share.target is not None and readjust.get(trade.id) == share.target
        )
        if adjust:
            _check_adjust(trade, share)
        change = _write(notes_repo, row, trade, share=share, adjust=adjust)
        if change.record is not None and change.record.applied_quantity is not None:
            fixed.append(trade)
        origin = touched.get(trade.id)
        if origin is not None:
            change = replace(change, day=origin.day, is_settlement=origin.is_settlement)
        touched[trade.id] = change
    return fixed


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
    everything, rows = _plan(repos, notes_repo, user_id, notes, guessing=False)
    planned = [item for item in everything if item.key in wanted]
    choices = _resolve(planned, assignments)
    fees = choices.fees
    learned = _learned({row.id: row.ticker for row in rows}, planned, choices)
    touched, removed, readjust = _revert_existing(repos, notes_repo, user_id, planned)
    creating = sum(len(found) for found in choices.launches.values())
    _require_rooms(
        repos, notes_repo, user_id, notes=len(planned), creating=creating, learned=learned
    )
    created: set[str] = set()
    adjusted: set[str] = set()
    written = 0
    corrected = 0
    names = [safe_file_name(file.name) for file in files]
    for item in planned:
        row = notes_repo.add(_note_row(user_id, item, names[item.source], files, choices))
        for launch in choices.launches.get(item.key, ()):
            created.add(_create(repos, notes_repo, row, item.lines[launch.line].trade, launch))
        shares = fees.get(item.key, {})
        fixed = _write_all(repos, notes_repo, row, shares, readjust=readjust, touched=touched)
        adjusted |= {trade.ticker for trade in fixed}
        corrected += len(fixed)
        written += len(shares)
    changes = [change for change in touched.values() if change.row.trade_date != change.day]
    try:
        kept = _validate(repos, user_id, changes)
    except DomainError as error:
        raise _unclosed(error) from error
    if created:
        repos.ledger.reapply_aliases(user_id, created)  # código antigo vira o de hoje
    _check_created(repos, user_id, created | removed | adjusted)
    notes_repo.remember_titles(user_id, learned)
    redated = sum(1 for change in kept if change.record is not None)
    label = names[0] if len(names) == 1 else f"{len(names)} arquivos"
    repos.audit.record(
        user_id,
        "brokerage_note.applied",
        f"{label}: {plural.count(len(planned), 'nota')}, "
        f"{plural.count(written, 'item', 'itens')}, {plural.count(creating, 'criado')}",
    )
    dates_kept = len(kept) < len(changes)
    return Applied(len(planned), written + creating, redated, dates_kept, creating, corrected)


def _revert_existing(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    planned: Sequence[PlannedNote],
) -> tuple[dict[uuid.UUID, _DateChange], set[str], dict[uuid.UUID, tuple[Decimal, Decimal]]]:
    """Desfaz as notas que serão aplicadas de novo.

    Devolve a mudança de data com o estado de antes do pedido (para onde voltar), os ativos
    tocados e, por lançamento, a correção que a nota fez (aplicar de novo a mantém).
    """
    touched: dict[uuid.UUID, _DateChange] = {}
    removed: set[str] = set()
    readjust: dict[uuid.UUID, tuple[Decimal, Decimal]] = {}
    for item in planned:
        existing = notes_repo.find_by_key(user_id, item.key)
        if existing is not None:
            back = _revert(repos, notes_repo, user_id, existing.id)
            touched.update({change.row.id: change for change in back.changes})
            removed |= {trade.ticker for trade in back.removed + back.unadjusted}
            readjust |= back.unadjusted_to
    return touched, removed, readjust


def _require_rooms(
    repos: Repositories,
    notes_repo: BrokerageNoteRepository,
    user_id: uuid.UUID,
    *,
    notes: int,
    creating: int,
    learned: Mapping[str, str],
) -> None:
    require_room(notes_repo.count(user_id), notes, MAX_NOTES_PER_USER)
    require_room(repos.ledger.count_trades(user_id), creating, MAX_TRADES_PER_USER)
    remembered = notes_repo.title_tickers(user_id)
    fresh = sum(1 for title in learned if title not in remembered)
    require_room(len(remembered), fresh, MAX_NOTE_TITLES_PER_USER)


def _unclosed(error: DomainError) -> NoteChoiceError:
    return NoteChoiceError(
        f"Com os lançamentos da nota, o histórico não fecha: {error} "
        "Lance antes as compras que faltam (pela nota mais antiga ou pelo Excel da B3)."
    )


def _check_created(repos: Repositories, user_id: uuid.UUID, tickers: set[str]) -> None:
    """Os ativos com lançamento criado, corrigido (ou apagado) pela nota continuam fechando."""
    try:
        revalidate(repos.ledger, user_id, tickers)
    except DomainError as error:
        raise _unclosed(error) from error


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
    done = _revert(repos, notes_repo, user_id, note_id)
    try:
        returned = len(_validate(repos, user_id, done.changes))
    except DomainError as error:
        raise _undo_unclosed(error) from error
    _check_removed(repos, user_id, {trade.ticker for trade in done.removed + done.unadjusted})
    repos.audit.record(
        user_id,
        "brokerage_note.deleted",
        f"{file_name}: {plural.count(done.restored, 'item', 'itens')}, "
        f"{plural.count(len(done.removed), 'apagado')}",
    )
    return Undone(done.restored, done.kept, returned < len(done.changes), len(done.removed))


def _undo_unclosed(error: DomainError) -> NoteChoiceError:
    return NoteChoiceError(
        "Esta nota criou ou corrigiu lançamentos que vendas posteriores usam: desfazê-la "
        f"deixaria o histórico sem fechar ({error}). Desfaça antes as notas mais novas."
    )


def _check_removed(repos: Repositories, user_id: uuid.UUID, tickers: set[str]) -> None:
    try:
        revalidate(repos.ledger, user_id, tickers)
    except DomainError as error:
        raise _undo_unclosed(error) from error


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
