"""Notas de corretagem em PDF: ler (prévia), aplicar as taxas, listar e desfazer (ADR 0017).

Nada é guardado entre a prévia e a gravação: a tela reenvia os arquivos, a senha e as
escolhas. Podem ir vários PDFs de uma vez (campo `file` repetido), com a mesma senha. A
senha não entra em validação nem em mensagem de erro (que ecoariam o valor).
"""

import hashlib
import uuid
from collections import Counter
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, model_validator

from carteira.adapters.connectors.sinacor.pdf import PdfPasswordError
from carteira.adapters.persistence.models import TradeRow
from carteira.adapters.persistence.repositories import BrokerageNoteRepository
from carteira.api.deps import (
    CurrentUserId,
    LoggedInUserId,
    PortfolioHeader,
    SessionFactory,
    brokerage_notes,
    checked_portfolio,
    import_repositories,
    portfolio_transaction,
    require_web_client,
)
from carteira.api.formatting import cents, plain
from carteira.api.note_upload import contents_of, refuse, slot, unprocessable
from carteira.api.report_gate import ReportGate, get_notes_gate
from carteira.api.routes.portfolio import LineErrorOut
from carteira.application import brokerage_notes as cases
from carteira.application import imports
from carteira.domain.errors import DomainError

router = APIRouter(prefix="/imports/brokerage-notes", tags=["notas de corretagem"])

MAX_CHOICES_TEXT = 400_000

Notes = Annotated[BrokerageNoteRepository, Depends(brokerage_notes)]
ImportRepos = Annotated[imports.Repositories, Depends(import_repositories)]
Gate = Annotated[ReportGate, Depends(get_notes_gate)]


class AssignmentIn(BaseModel):
    """`trade_id`: as taxas vão para esse lançamento. `ticker`: a linha vira um lançamento
    novo desse ativo (ADR 0028). Um dos dois. `adjust` (só com `trade_id`, na linha ligada à
    mão): o lançamento passa a ter a quantidade e o preço da nota."""

    note: str = Field(min_length=64, max_length=64)
    line: int = Field(ge=0, le=cases.MAX_ASSIGNMENTS)
    trade_id: uuid.UUID | None = None
    ticker: str | None = Field(default=None, min_length=1, max_length=12)
    adjust: bool = False

    @model_validator(mode="after")
    def _one_target(self) -> "AssignmentIn":
        if (self.trade_id is None) == (self.ticker is None):
            msg = "trade_id or ticker"
            raise ValueError(msg)
        if self.adjust and self.trade_id is None:
            msg = "adjust needs trade_id"
            raise ValueError(msg)
        return self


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
    # Só quando falta: por que (nada nos dias, outro ativo, diferente, já usado).
    reason: Literal["no_trades", "no_asset", "different", "taken", "rights"] | None
    trade_ids: list[uuid.UUID]
    previous_trade_id: uuid.UUID | None
    # Casou (ou oferece) lançamento até 5 dias fora das datas da nota.
    near: bool = False
    # Código provável para lançar pela nota (o da nota, o lembrado ou o do cadastro).
    suggested_ticker: str | None = None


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
    created: int = 0  # lançamentos criados pela nota
    adjusted: int = 0  # lançamentos que passaram a ter a quantidade e o preço da nota


class UndoneOut(BaseModel):
    restored: int
    kept: int
    dates_kept: bool
    removed: int = 0  # lançamentos criados pela nota e apagados


class SavedNoteOut(BaseModel):
    id: uuid.UUID
    number: str
    trade_date: date
    costs: str
    withheld: str
    file_name: str
    trades: int
    created_at: datetime
    left_out: int = 0  # linhas que ficaram sem aplicar: a nota está pendente
    rights_left_out: int = 0  # delas, direitos ou recibos de subscrição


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
                reason=line.match.reason.value if line.match.reason else None,
                trade_ids=[uuid.UUID(key) for key in line.match.keys],
                previous_trade_id=uuid.UUID(line.previous) if line.previous else None,
                near=line.match.near,
                suggested_ticker=line.suggested,
            )
            for line in item.lines
        ],
    )


# Ler os PDFs leva até `BATCH_SECONDS` (80 s): sem transação aberta enquanto isso (o
# Postgres encerra a parada por mais de 1 min); a carteira é conferida antes e de novo depois.
_LONG = [Depends(require_web_client), Depends(checked_portfolio)]


@router.post("/preview", dependencies=_LONG)
def preview(
    *,
    user_id: LoggedInUserId,
    factory: SessionFactory,
    gate: Gate,
    file: Annotated[list[UploadFile], File()],
    password: Annotated[str, Form()] = "",
    x_carteira_portfolio: PortfolioHeader = None,
) -> PreviewOut:
    with slot(gate, user_id):
        reads = cases.read_files(contents_of(file, password), password)
        if len(reads) == 1 and reads[0].problem:
            refuse(reads[0].problem)
        # posição de cada arquivo lido entre os que vieram
        where = [index for index, read in enumerate(reads) if read.result]
        results = [read.result for read in reads if read.result]
        with portfolio_transaction(factory, user_id, x_carteira_portfolio) as (session, wallet):
            repos = import_repositories(session, wallet)
            notes = BrokerageNoteRepository(session, wallet)
            try:
                found = cases.preview(repos, notes, user_id, results)
            except DomainError as exc:
                raise unprocessable(str(exc)) from None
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


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=_LONG)
def apply(
    *,
    user_id: LoggedInUserId,
    factory: SessionFactory,
    gate: Gate,
    file: Annotated[list[UploadFile], File()],
    assignments: Annotated[str, Form(max_length=MAX_CHOICES_TEXT)],
    password: Annotated[str, Form()] = "",
    x_carteira_portfolio: PortfolioHeader = None,
) -> AppliedOut:
    try:
        choices = [
            cases.Assignment(c.note, c.line, c.trade_id, c.ticker, adjust=c.adjust)
            for c in _CHOICES.validate_json(assignments)
        ]
    except ValidationError:
        raise unprocessable("Escolhas fora do formato. Leia a nota de novo.") from None
    with slot(gate, user_id):
        contents = contents_of(file, password)
        sources: list[cases.NoteFile] = []
        reads = cases.read_files(contents, password)
        for number, (upload, content, read) in enumerate(
            zip(file, contents, reads, strict=True), start=1
        ):
            if read.result is None:
                assert read.problem is not None  # noqa: S101 - sem resultado há motivo
                refuse(read.problem, number if len(file) > 1 else None)
            digest = hashlib.sha256(content).hexdigest()
            sources.append(cases.NoteFile(upload.filename or "", digest, read.result))
        with portfolio_transaction(factory, user_id, x_carteira_portfolio, lock=True) as (
            session,
            wallet,
        ):
            repos = import_repositories(session, wallet)
            notes = BrokerageNoteRepository(session, wallet)
            try:
                done = cases.apply_notes(repos, notes, user_id, sources, assignments=choices)
            except DomainError as exc:
                raise unprocessable(str(exc)) from None
    return AppliedOut(
        notes=done.notes,
        trades=done.trades,
        redated=done.redated,
        dates_kept=done.dates_kept,
        created=done.created,
        adjusted=done.adjusted,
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
            left_out=row.left_out,
            rights_left_out=row.rights_left_out,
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
        raise unprocessable(str(exc)) from None
    return UndoneOut(
        restored=done.restored, kept=done.kept, dates_kept=done.dates_kept, removed=done.removed
    )
