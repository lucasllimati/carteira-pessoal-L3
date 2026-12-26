"""Garantias e notas em Finanças, sempre da pessoa da sessão.

- `GET`/`POST /finance/warranties`, `PUT`/`DELETE /finance/warranties/{id}`: o que é, a compra e
  até quando a garantia vale.
- `PUT /finance/warranties/{id}/file` (multipart `file`, até 2 MB) guarda a nota; `GET` baixa,
  sempre como download, com os mesmos cabeçalhos dos comprovantes.

Garantia de outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import Fin, finance_errors
from carteira.application.finance import warranties as cases
from carteira.application.finance.attachments import AttachmentTooLargeError
from carteira.domain.finance.attachments import MAX_ATTACHMENT_BYTES


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/finance/warranties",
    tags=["finanças"],
    dependencies=[Depends(require_web_client), Depends(_no_store)],
)
_FIRST_DAY, _LAST_DAY = date(1971, 1, 1), date(2099, 12, 31)


class WarrantyIn(BaseModel):
    name: str = Field(min_length=1, max_length=cases.MAX_NAME)
    bought_on: date = Field(ge=_FIRST_DAY, le=_LAST_DAY)
    ends_on: date = Field(ge=_FIRST_DAY, le=_LAST_DAY)

    def to_input(self) -> cases.WarrantyInput:
        return cases.WarrantyInput(**self.model_dump())


class WarrantyOut(BaseModel):
    id: uuid.UUID
    name: str
    bought_on: date
    ends_on: date
    # Nulos sem a nota.
    kind: str | None
    size_bytes: int | None
    file_name: str | None


def _out(view: cases.WarrantyView) -> WarrantyOut:
    return WarrantyOut(
        id=view.id,
        name=view.data.name,
        bought_on=view.data.bought_on,
        ends_on=view.data.ends_on,
        kind=view.kind.value if view.kind else None,
        size_bytes=view.size_bytes,
        file_name=view.file_name,
    )


@contextmanager
def _errors() -> Iterator[None]:
    with finance_errors():
        try:
            yield
        except AttachmentTooLargeError as exc:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, str(exc)) from None


@router.get("")
def list_warranties(fin: Fin) -> list[WarrantyOut]:
    with _errors():
        return [_out(view) for view in cases.list_warranties(fin)]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_warranty(body: WarrantyIn, fin: Fin, today: Today) -> WarrantyOut:
    with _errors():
        return _out(cases.create_warranty(fin, body.to_input(), today))


@router.put("/{warranty_id}")
def update_warranty(
    warranty_id: uuid.UUID, body: WarrantyIn, fin: Fin, today: Today
) -> WarrantyOut:
    with _errors():
        return _out(cases.update_warranty(fin, warranty_id, body.to_input(), today))


@router.delete("/{warranty_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_warranty(warranty_id: uuid.UUID, fin: Fin) -> Response:
    with _errors():
        cases.delete_warranty(fin, warranty_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{warranty_id}/file")
def set_file(warranty_id: uuid.UUID, file: Annotated[UploadFile, File()], fin: Fin) -> WarrantyOut:
    # Lê no máximo um byte além do teto: o resto do arquivo nunca entra na memória.
    content = file.file.read(MAX_ATTACHMENT_BYTES + 1)
    with _errors():
        return _out(cases.set_file(fin, warranty_id, content))


@router.get(
    "/{warranty_id}/file",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def download_file(warranty_id: uuid.UUID, fin: Fin) -> Response:
    with _errors():
        view, content = cases.read_file(fin, warranty_id)
    return Response(
        content=content,
        media_type=view.kind.media_type if view.kind else None,
        headers={
            "Content-Disposition": f'attachment; filename="{view.file_name}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
        },
    )
