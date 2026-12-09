"""Comprovantes dos lançamentos de Finanças (PDF ou imagem), cifrados com a chave da pessoa.

- `POST /finance/transactions/{id}/attachments` (multipart `file`): até 2 MB; o tipo vem
  dos primeiros bytes (PDF, PNG, JPEG, WebP), nunca do nome nem do Content-Type. O nome
  enviado é descartado. Conta como importação no limitador por minuto.
- `GET /finance/transactions/{id}/attachments`: a lista (sem conteúdo).
- `GET /finance/attachments/{id}`: o arquivo, só para a dona, sempre como download
  (`Content-Disposition: attachment` com nome montado no servidor), `no-store`, `nosniff`
  e `Content-Security-Policy: sandbox` (um PDF aberto direto não roda nada).
- `DELETE /finance/attachments/{id}`.

Lançamento ou comprovante de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from carteira.api.deps import require_web_client
from carteira.api.routes.finance import Fin
from carteira.application.finance import attachments as cases
from carteira.application.finance.context import FinanceNotFoundError
from carteira.core.crypto import DecryptionError
from carteira.domain.errors import DomainError
from carteira.domain.finance.attachments import MAX_ATTACHMENT_BYTES


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/finance",
    tags=["finanças"],
    dependencies=[Depends(require_web_client), Depends(_no_store)],
)


class AttachmentOut(BaseModel):
    id: uuid.UUID
    transaction_id: uuid.UUID
    kind: str
    size_bytes: int
    file_name: str
    created_at: datetime


def _out(view: cases.AttachmentView) -> AttachmentOut:
    return AttachmentOut(
        id=view.id,
        transaction_id=view.transaction_id,
        kind=view.kind.value,
        size_bytes=view.size_bytes,
        file_name=view.file_name,
        created_at=view.created_at,
    )


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except FinanceNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except cases.AttachmentTooLargeError as exc:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None
    except DecryptionError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "A chave de cifra do servidor (APP_MASTER_KEY) mudou: os dados de Finanças não abrem.",
        ) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.post("/transactions/{transaction_id}/attachments", status_code=status.HTTP_201_CREATED)
def add_attachment(
    transaction_id: uuid.UUID, file: Annotated[UploadFile, File()], fin: Fin
) -> AttachmentOut:
    # Lê no máximo um byte além do teto: o resto do arquivo nunca entra na memória.
    content = file.file.read(MAX_ATTACHMENT_BYTES + 1)
    with _errors():
        return _out(cases.add_attachment(fin, transaction_id, content))


@router.get("/transactions/{transaction_id}/attachments")
def list_attachments(transaction_id: uuid.UUID, fin: Fin) -> list[AttachmentOut]:
    with _errors():
        return [_out(view) for view in cases.list_attachments(fin, transaction_id)]


@router.get(
    "/attachments/{attachment_id}",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def download_attachment(attachment_id: uuid.UUID, fin: Fin) -> Response:
    with _errors():
        found = cases.read_attachment(fin, attachment_id)
    return Response(
        content=found.content,
        media_type=found.view.kind.media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{found.view.file_name}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
        },
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attachment(attachment_id: uuid.UUID, fin: Fin) -> Response:
    with _errors():
        cases.delete_attachment(fin, attachment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
