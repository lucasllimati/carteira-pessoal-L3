"""Notas de corretagem em PDF: ler (prévia), aplicar as taxas, listar e desfazer (ADR 0017).

Nada é guardado entre a prévia e a gravação: a tela reenvia os arquivos, a senha e as
escolhas. Podem ir vários PDFs de uma vez (campo `file` repetido), com a mesma senha. A
senha não entra em validação nem em mensagem de erro (que ecoariam o valor).
"""

import hashlib
import uuid
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from typing import Annotated, Literal, NoReturn

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from carteira.adapters.connectors.sinacor.pdf import NotAPdfError, PdfPasswordError
from carteira.adapters.persistence.models import TradeRow
from carteira.adapters.persistence.repositories import BrokerageNoteRepository
from carteira.api.deps import (
    CurrentUserId,
    brokerage_notes,
    import_repositories,
    require_web_client,
)
from carteira.api.formatting import cents, plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_notes_gate
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES, LineErrorOut
from carteira.application import brokerage_notes as cases
from carteira.application import imports
from carteira.domain.errors import DomainError

router = APIRouter(prefix="/imports/brokerage-notes", tags=["notas de corretagem"])

MAX_PASSWORD = 128
MAX_FILES = 30
MAX_BATCH_BYTES = 10 * 1024 * 1024  # o envio inteiro; cada arquivo segue o limite de 2 MB
MAX_CHOICES_TEXT = 400_000

Notes = Annotated[BrokerageNoteRepository, Depends(brokerage_notes)]
ImportRepos = Annotated[imports.Repositories, Depends(import_repositories)]
Gate = Annotated[ReportGate, Depends(get_notes_gate)]


class AssignmentIn(BaseModel):
    note: str = Field(min_length=64, max_length=64)
    line: int = Field(ge=0, le=cases.MAX_ASSIGNMENTS)
    trade_id: uuid.UUID


_CHOICES = TypeAdapter(
    Annotated[list[AssignmentIn], Field(min_length=1, max_length=cases.MAX_ASSIGNMENTS)]
)


class LineOut(BaseModel):
    side: Literal["buy", "sell"]
    ticker: str | None
    title: str
    quantity: str
    price: str
    value: str
    fee: str
    status: Literal["matched", "ambiguous", "missing"]
    trade_ids: list[uuid.UUID]
    previous_trade_id: uuid.UUID | None


class NoteOut(BaseModel):
    key: str
    file: int
    number: str
    trade_date: date
    settlement_date: date
    costs: str
    withheld: str
    withheld_retained: bool  # saiu do líquido: vale na apuração do IR
    applied: bool
    lines: list[LineOut]


class SavedTradeOut(BaseModel):
    id: uuid.UUID
    trade_date: date
    is_settlement_date: bool
    ticker: str
    side: Literal["buy", "sell"]
    quantity: str
    price: str
    fees: str


class FileOut(BaseModel):
    """Um arquivo do envio, na ordem em que veio: quantas notas deu, ou por que não deu."""

    notes: int
    error: str | None
    code: str | None


class NoteErrorOut(LineErrorOut):
    file: int


class PreviewOut(BaseModel):
    files: list[FileOut]
    notes: list[NoteOut]
    trades: list[SavedTradeOut]
    errors: list[NoteErrorOut]


class AppliedOut(BaseModel):
    notes: int
    trades: int
    redated: int
    dates_kept: bool


class UndoneOut(BaseModel):
    restored: int
    kept: int
    dates_kept: bool


class SavedNoteOut(BaseModel):
    id: uuid.UUID
    number: str
    trade_date: date
    costs: str
    withheld: str
    file_name: str
    trades: int
    created_at: datetime


@contextmanager
def _slot(gate: ReportGate, user_id: uuid.UUID) -> Iterator[None]:
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Ainda lendo a nota anterior."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _contents(files: list[UploadFile], password: str) -> list[bytes]:
    if len(password) > MAX_PASSWORD:
        raise _unprocessable("Senha grande demais.")
    if len(files) > MAX_FILES:
        raise _unprocessable(f"Escolha no máximo {MAX_FILES} arquivos por vez.")
    found: list[bytes] = []
    total = 0
    for number, file in enumerate(files, start=1):
        content = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            which = f"O arquivo {number} é" if len(files) > 1 else "Arquivo"
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, f"{which} maior que 2 MB.")
        total += len(content)
        if total > MAX_BATCH_BYTES:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, "Os arquivos juntos passam de 10 MB."
            )
        found.append(content)
    return found


def _refuse(problem: DomainError, number: int | None = None) -> NoReturn:
    """O motivo de um arquivo não ter sido lido, como resposta do pedido inteiro."""
    message = f"Arquivo {number}: {problem}" if number else str(problem)
    if isinstance(problem, NotAPdfError):
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, message)
    if isinstance(problem, PdfPasswordError):
        # o `main` responde com o `code` que a tela usa
        raise PdfPasswordError(message, code=problem.code)
    raise _unprocessable(message)


def _file_out(read: cases.FileRead, notes: int) -> FileOut:
    problem = read.problem
    return FileOut(
        notes=notes,
        error=str(problem) if problem else None,
        code=problem.code if isinstance(problem, PdfPasswordError) else None,
    )


def _trade_out(row: TradeRow) -> SavedTradeOut:
    return SavedTradeOut(
        id=row.id,
        trade_date=row.trade_date,
        is_settlement_date=row.is_settlement_date,
        ticker=row.ticker,
        side="buy" if row.side == "buy" else "sell",
        quantity=plain(row.quantity),
        price=plain(row.unit_price),
        fees=cents(row.fees),
    )


def _note_out(item: cases.PlannedNote, file: int) -> NoteOut:
    note = item.note
    return NoteOut(
        key=item.key,
        file=file,
        number=note.number,
        trade_date=note.trade_date,
        settlement_date=note.settlement_date,
        costs=cents(note.costs),
        withheld=cents(note.withheld),
        withheld_retained=note.withheld_retained,
        applied=item.applied,
        lines=[
            LineOut(
                side=line.trade.side.value,
                ticker=line.trade.ticker,
                title=line.trade.title,
                quantity=plain(line.trade.quantity),
                price=plain(line.trade.price),
                value=cents(line.trade.value),
                fee=cents(line.fee),
                status=line.match.status.value,
                trade_ids=[uuid.UUID(key) for key in line.match.keys],
                previous_trade_id=uuid.UUID(line.previous) if line.previous else None,
            )
            for line in item.lines
        ],
    )


@router.post("/preview", dependencies=[Depends(require_web_client)])
def preview(
    *,
    user_id: CurrentUserId,
    repos: ImportRepos,
    notes: Notes,
    gate: Gate,
    file: Annotated[list[UploadFile], File()],
    password: Annotated[str, Form()] = "",
) -> PreviewOut:
    with _slot(gate, user_id):
        reads = cases.read_files(_contents(file, password), password)
        if len(reads) == 1 and reads[0].problem:
            _refuse(reads[0].problem)
        # posição de cada arquivo lido entre os que vieram
        where = [index for index, read in enumerate(reads) if read.result]
        results = [read.result for read in reads if read.result]
        try:
            found = cases.preview(repos, notes, user_id, results)
        except DomainError as exc:
            raise _unprocessable(str(exc)) from None
    sources = Counter(where[item.source] for item in found.notes)
    return PreviewOut(
        files=[_file_out(read, sources[index]) for index, read in enumerate(reads)],
        notes=[_note_out(item, where[item.source]) for item in found.notes],
        trades=[_trade_out(row) for row in found.candidates],
        errors=[
            NoteErrorOut(file=where[source], line=e.line, message=e.message)
            for source, e in found.errors
        ],
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def apply(
    *,
    user_id: CurrentUserId,
    repos: ImportRepos,
    notes: Notes,
    gate: Gate,
    file: Annotated[list[UploadFile], File()],
    assignments: Annotated[str, Form(max_length=MAX_CHOICES_TEXT)],
    password: Annotated[str, Form()] = "",
) -> AppliedOut:
    try:
        choices = [
            cases.Assignment(c.note, c.line, c.trade_id)
            for c in _CHOICES.validate_json(assignments)
        ]
    except ValidationError:
        raise _unprocessable("Escolhas fora do formato. Leia a nota de novo.") from None
    with _slot(gate, user_id):
        contents = _contents(file, password)
        sources: list[cases.NoteFile] = []
        reads = cases.read_files(contents, password)
        for number, (upload, content, read) in enumerate(
            zip(file, contents, reads, strict=True), start=1
        ):
            if read.result is None:
                assert read.problem is not None  # noqa: S101 - sem resultado há motivo
                _refuse(read.problem, number if len(file) > 1 else None)
            digest = hashlib.sha256(content).hexdigest()
            sources.append(cases.NoteFile(upload.filename or "", digest, read.result))
        try:
            done = cases.apply_notes(repos, notes, user_id, sources, assignments=choices)
        except DomainError as exc:
            raise _unprocessable(str(exc)) from None
    return AppliedOut(
        notes=done.notes, trades=done.trades, redated=done.redated, dates_kept=done.dates_kept
    )


@router.get("")
def list_notes(user_id: CurrentUserId, notes: Notes) -> list[SavedNoteOut]:
    return [
        SavedNoteOut(
            id=row.id,
            number=row.number,
            trade_date=row.trade_date,
            costs=cents(row.costs),
            withheld=cents(row.withheld),
            file_name=row.file_name,
            trades=count,
            created_at=row.created_at,
        )
        for row, count in cases.note_summaries(notes, user_id)
    ]


@router.delete("/{note_id}", dependencies=[Depends(require_web_client)])
def undo(note_id: str, user_id: CurrentUserId, repos: ImportRepos, notes: Notes) -> UndoneOut:
    try:
        wanted = uuid.UUID(note_id)
        done = cases.undo_note(repos, notes, user_id, wanted)
    except (ValueError, cases.NoteNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nota não encontrada.") from None
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    return UndoneOut(restored=done.restored, kept=done.kept, dates_kept=done.dates_kept)
