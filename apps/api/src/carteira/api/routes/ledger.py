"""Carteira salva: importar arquivos, listar/desfazer importações e ler a carteira."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.api.deps import CurrentUserId, ledger, require_web_client
from carteira.api.routes.portfolio import (
    MAX_UPLOAD_BYTES,
    LineErrorOut,
    PreviewOut,
    build_portfolio_response,
    get_quote_provider,
)
from carteira.application import imports
from carteira.application.portfolio_preview import UnsupportedFileTypeError
from carteira.domain.errors import DomainError
from carteira.domain.market import QuoteProvider

router = APIRouter(tags=["carteira"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]


class ImportOut(BaseModel):
    import_id: uuid.UUID
    source: str
    file_name: str
    trades_read: int
    inserted: int
    duplicates: int
    already_imported: bool
    errors: list[LineErrorOut]


class ImportSummaryOut(BaseModel):
    id: uuid.UUID
    source: str
    file_name: str
    trades_read: int
    trades_inserted: int
    created_at: datetime


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


@router.post(
    "/imports", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)]
)
def create_import(
    *, user_id: CurrentUserId, repo: Ledger, file: Annotated[UploadFile, File()]
) -> ImportOut:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que 2 MB.")
    try:
        result = imports.import_file(repo, user_id, file.filename or "", content)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    except ArithmeticError:
        raise _unprocessable("Valores do arquivo fora do intervalo aceito.") from None
    return ImportOut(
        import_id=result.import_id,
        source=result.source,
        file_name=result.file_name,
        trades_read=result.trades_read,
        inserted=result.inserted,
        duplicates=result.duplicates,
        already_imported=result.already_imported,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
    )


@router.get("/imports")
def list_imports(user_id: CurrentUserId, repo: Ledger) -> list[ImportSummaryOut]:
    return [
        ImportSummaryOut(
            id=row.id,
            source=row.source,
            file_name=row.file_name,
            trades_read=row.trades_read,
            trades_inserted=row.trades_inserted,
            created_at=row.created_at,
        )
        for row in repo.list_imports(user_id)
    ]


@router.delete(
    "/imports/{import_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_import(import_id: str, user_id: CurrentUserId, repo: Ledger) -> Response:
    try:
        parsed_id = uuid.UUID(import_id)
        imports.delete_import(repo, user_id, parsed_id)
    except (ValueError, imports.ImportNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Importação não encontrada.") from None
    except imports.ImportInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/portfolio")
def portfolio(
    *,
    user_id: CurrentUserId,
    repo: Ledger,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query(description="Busca cotações (envia só os tickers)")] = False,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> PreviewOut:
    if quotes:
        # Buscar cotações envia dados a terceiro: exige o mesmo anti-CSRF das mutações,
        # para um site externo não disparar isso abrindo a URL com o cookie da sessão.
        require_web_client(x_carteira_client, sec_fetch_site)
    try:
        result = imports.load_portfolio(repo, user_id)
    except DomainError as exc:  # pragma: no cover - o ledger é validado em cada importação
        raise _unprocessable(str(exc)) from None
    return build_portfolio_response(result, quotes=quotes, provider=provider)
