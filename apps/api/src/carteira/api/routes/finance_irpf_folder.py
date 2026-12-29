"""Pasta de comprovantes do ano, sempre da pessoa da sessão.

- `GET /finance/irpf-folder?year=AAAA`: gastos com saúde, educação e previdência (e a etiqueta
  "irpf"), com quantos comprovantes cada um tem.
- `GET /finance/irpf-folder/zip?year=AAAA`: os comprovantes e uma lista em CSV.

Não diz o que é dedutível. Anti-CSRF no roteador inteiro.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel

from carteira.api.deps import require_web_client
from carteira.api.routes.finance import (
    Fin,
    Gate,
    TransactionOut,
    finance_errors,
    finance_slot,
    transaction_out,
)
from carteira.application.finance.attachments import InvalidAttachmentError
from carteira.application.finance.irpf_folder import folder_zip, irpf_folder

router = APIRouter(
    prefix="/finance/irpf-folder",
    tags=["finanças"],
    dependencies=[Depends(require_web_client)],
)
Year = Annotated[int, Query(ge=2000, le=2100)]


class FolderEntryOut(BaseModel):
    entry: TransactionOut
    receipts: int


class FolderGroupOut(BaseModel):
    name: str
    entries: list[FolderEntryOut]


@router.get("")
def folder(fin: Fin, gate: Gate, year: Year) -> list[FolderGroupOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        groups = irpf_folder(fin, year)
    return [
        FolderGroupOut(
            name=group.name,
            entries=[
                FolderEntryOut(entry=transaction_out(one.entry), receipts=len(one.receipts))
                for one in group.entries
            ],
        )
        for group in groups
    ]


@router.get("/zip", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
def download(fin: Fin, gate: Gate, year: Year) -> Response:
    with finance_slot(gate, fin.user_id), finance_errors():
        try:
            content = folder_zip(fin, irpf_folder(fin, year))
        except InvalidAttachmentError as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(
        content=content,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="comprovantes-{year}.zip"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
