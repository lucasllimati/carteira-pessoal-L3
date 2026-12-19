"""Notas de aluguel (empréstimo) em PDF: enviar, ver o que segue emprestado e o rendimento
por ano, e apagar. Mesmos limites e cuidados do envio das notas de negociação (ADR 0017):
o PDF não é guardado e a senha não aparece em validação nem em erro.
"""

import hashlib
import uuid
from collections.abc import Mapping
from datetime import date
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel

from carteira.adapters.connectors.sinacor.pdf import PdfPasswordError
from carteira.adapters.persistence.models import LendingSettlementRow
from carteira.adapters.persistence.repositories import LendingRepository
from carteira.api.deps import (
    CurrentUserId,
    LoggedInUserId,
    PortfolioHeader,
    SessionFactory,
    checked_portfolio,
    import_repositories,
    lending,
    portfolio_transaction,
    require_web_client,
)
from carteira.api.formatting import cents, plain
from carteira.api.note_upload import contents_of, refuse, slot, unprocessable
from carteira.api.report_gate import ReportGate, get_notes_gate
from carteira.api.routes.portfolio import LineErrorOut
from carteira.application import imports
from carteira.application import lending as cases
from carteira.domain.errors import DomainError
from carteira.domain.ticker_alias import resolve

router = APIRouter(
    prefix="/imports/lending-notes",
    tags=["notas de aluguel"],
    dependencies=[Depends(require_web_client)],
)

Lending = Annotated[LendingRepository, Depends(lending)]
ImportRepos = Annotated[imports.Repositories, Depends(import_repositories)]
Gate = Annotated[ReportGate, Depends(get_notes_gate)]


class LendingFileOut(BaseModel):
    contracts: int
    error: str | None
    code: str | None


class LendingSheetOut(LineErrorOut):
    file: int


class LendingSavedOut(BaseModel):
    saved: int
    repeated: int
    files: list[LendingFileOut]
    errors: list[LendingSheetOut]
    warnings: list[LendingSheetOut]


class SettlementOut(BaseModel):
    id: uuid.UUID
    note_number: str
    lender: bool
    ticker: str
    opened_on: date
    due_on: date
    settled_on: date
    rate: str
    quantity_original: int
    quantity_settled: int
    quantity_open: int
    contract_value: str
    gross: str
    withheld: str
    net: str


class LendingYearOut(BaseModel):
    year: int
    count: int
    gross: str
    withheld: str
    net: str


class LendingOut(BaseModel):
    open: list[SettlementOut]
    years: list[LendingYearOut]
    settlements: list[SettlementOut]


def _out(row: LendingSettlementRow, aliases: Mapping[str, str]) -> SettlementOut:
    return SettlementOut(
        id=row.id,
        note_number=row.note_number,
        lender=row.lender,
        ticker=resolve(aliases, row.ticker),
        opened_on=row.opened_on,
        due_on=row.due_on,
        settled_on=row.settled_on,
        rate=plain(row.rate),
        quantity_original=row.quantity_original,
        quantity_settled=row.quantity_settled,
        quantity_open=row.quantity_open,
        contract_value=cents(row.contract_value),
        gross=cents(row.gross),
        withheld=cents(row.withheld),
        net=cents(row.net),
    )


def _file_out(read: cases.FileRead) -> LendingFileOut:
    problem = read.problem
    return LendingFileOut(
        contracts=len(read.result.settlements) if read.result else 0,
        error=str(problem) if problem else None,
        code=problem.code if isinstance(problem, PdfPasswordError) else None,
    )


# Ler os PDFs pode passar de 1 min: sem transação aberta enquanto isso (ver brokerage_notes).
@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(checked_portfolio)])
def upload(
    *,
    user_id: LoggedInUserId,
    factory: SessionFactory,
    gate: Gate,
    file: Annotated[list[UploadFile], File()],
    password: Annotated[str, Form()] = "",
    x_carteira_portfolio: PortfolioHeader = None,
) -> LendingSavedOut:
    with slot(gate, user_id):
        contents = contents_of(file, password)
        reads = cases.read_files(contents, password)
        if len(reads) == 1 and reads[0].problem:
            refuse(reads[0].problem)
        sources = [
            cases.LendingFile(sent.filename or "", hashlib.sha256(raw).hexdigest(), read.result)
            for sent, raw, read in zip(file, contents, reads, strict=True)
            if read.result
        ]
        with portfolio_transaction(factory, user_id, x_carteira_portfolio, lock=True) as (
            session,
            wallet,
        ):
            repos = import_repositories(session, wallet)
            repo = LendingRepository(session, wallet)
            try:
                done = cases.save_notes(repos, repo, user_id, sources)
            except DomainError as exc:
                raise unprocessable(str(exc)) from None
    sheets = [(number, read.result) for number, read in enumerate(reads) if read.result]
    return LendingSavedOut(
        saved=done.saved,
        repeated=done.repeated,
        files=[_file_out(read) for read in reads],
        errors=[
            LendingSheetOut(file=n, line=e.line, message=e.message)
            for n, result in sheets
            for e in result.errors
        ],
        warnings=[
            LendingSheetOut(file=n, line=e.line, message=e.message)
            for n, result in sheets
            for e in result.warnings
        ],
    )


@router.get("")
def show(user_id: CurrentUserId, repo: Lending, repos: ImportRepos) -> LendingOut:
    found = cases.overview(repo, user_id)
    # O código de hoje: "TRPL4 agora é ISAE4" vale aqui também.
    aliases = repos.aliases.mapping(user_id)
    return LendingOut(
        open=[_out(row, aliases) for row in found.open],
        years=[
            LendingYearOut(
                year=t.year,
                count=t.count,
                gross=cents(t.gross),
                withheld=cents(t.withheld),
                net=cents(t.net),
            )
            for t in found.years
        ],
        settlements=[_out(row, aliases) for row in found.rows],
    )


@router.delete("/by-note/{note_number}", status_code=status.HTTP_204_NO_CONTENT)
def remove_note(
    note_number: Annotated[str, Path(min_length=1, max_length=15, pattern=r"^[0-9A-Za-z-]+$")],
    user_id: CurrentUserId,
    repos: ImportRepos,
    repo: Lending,
) -> Response:
    try:
        cases.delete_note(repos, repo, user_id, note_number)
    except cases.LendingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nota não encontrada.") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/{settlement_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(
    settlement_id: str, user_id: CurrentUserId, repos: ImportRepos, repo: Lending
) -> Response:
    try:
        cases.delete_settlement(repos, repo, user_id, uuid.UUID(settlement_id))
    except (ValueError, cases.LendingNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contrato não encontrado.") from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
