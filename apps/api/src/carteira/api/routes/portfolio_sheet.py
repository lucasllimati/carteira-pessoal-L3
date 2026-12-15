"""Planilha de compras e vendas da carteira: baixar, conferir a editada e gravar.

Sempre da pessoa da sessão e da carteira do header. `POST /trades/sheet/preview` não grava
nada; `POST /trades/sheet` exige a impressão digital do que foi conferido (409 se mudou).
"""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.api.deps import CurrentUserId, audit, ledger, require_web_client
from carteira.api.formatting import money_out, plain
from carteira.api.note_upload import slot
from carteira.api.report_gate import ReportGate, get_sheet_gate
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES, LineErrorOut
from carteira.application import portfolio_sheet as sheets
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade

router = APIRouter(
    prefix="/trades/sheet", tags=["planilha"], dependencies=[Depends(require_web_client)]
)
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
Gate = Annotated[ReportGate, Depends(get_sheet_gate)]

# O que a tela mostra de cada grupo; as outras entram sem dar para desmarcar uma a uma.
MAX_LISTED = 500
_WAITING = "A planilha anterior ainda está sendo lida. Tente de novo em instantes."
_MEDIA = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}


class SheetTradeOut(BaseModel):
    trade_date: date
    ticker: str
    side: str
    quantity: str
    unit_price: str
    fees: str
    currency: str


class SheetChangeOut(BaseModel):
    key: str
    line: int | None
    before: SheetTradeOut | None
    after: SheetTradeOut | None


class SheetGroupOut(BaseModel):
    total: int
    items: list[SheetChangeOut]


class SheetPreviewOut(BaseModel):
    fingerprint: str
    updates: SheetGroupOut
    creates: SheetGroupOut
    missing: SheetGroupOut  # na carteira, mas não na planilha
    unchanged: int
    unknown_ids: int
    can_delete_missing: bool
    errors: list[LineErrorOut]  # as primeiras
    error_total: int


class SheetAppliedOut(BaseModel):
    updated: int
    created: int
    deleted: int


def _trade_out(trade: Trade | None) -> SheetTradeOut | None:
    if trade is None:
        return None
    return SheetTradeOut(
        trade_date=trade.trade_date,
        ticker=trade.ticker,
        side=trade.side.value,
        quantity=plain(trade.quantity),
        unit_price=plain(trade.unit_price.amount),
        fees=money_out(trade.fees),
        currency=trade.unit_price.currency,
    )


def _group(changes: tuple[sheets.SheetChange, ...]) -> SheetGroupOut:
    return SheetGroupOut(
        total=len(changes),
        items=[
            SheetChangeOut(
                key=change.key,
                line=change.line,
                before=_trade_out(change.before),
                after=_trade_out(change.after),
            )
            for change in changes[:MAX_LISTED]
        ],
    )


def _read(file: UploadFile) -> bytes:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que 2 MB.")
    return content


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


@router.get("")
def download_sheet(
    user_id: CurrentUserId,
    repo: Ledger,
    audit_repo: Audit,
    gate: Gate,
    file_format: Literal["xlsx", "csv"] = "xlsx",
) -> Response:
    with slot(gate, user_id, _WAITING):
        content = sheets.export_sheet(repo, audit_repo, user_id, file_format)
    name = f"compras-e-vendas-{datetime.now(UTC).date().isoformat()}.{file_format}"
    return Response(
        content,
        media_type=_MEDIA[file_format],
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/preview")
def preview_sheet(
    *, user_id: CurrentUserId, repo: Ledger, gate: Gate, file: Annotated[UploadFile, File()]
) -> SheetPreviewOut:
    content = _read(file)
    try:
        with slot(gate, user_id, _WAITING):
            plan = sheets.plan_sheet(repo, user_id, content)
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    except ArithmeticError:
        raise _unprocessable("Valores do arquivo fora do intervalo aceito.") from None
    return SheetPreviewOut(
        fingerprint=plan.fingerprint,
        updates=_group(plan.updates),
        creates=_group(plan.creates),
        missing=_group(plan.missing),
        unchanged=plan.unchanged,
        unknown_ids=plan.unknown_ids,
        can_delete_missing=plan.can_delete_missing,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in plan.errors],
        error_total=plan.error_total,
    )


@router.post("")
def apply_sheet(
    *,
    user_id: CurrentUserId,
    repo: Ledger,
    audit_repo: Audit,
    gate: Gate,
    file: Annotated[UploadFile, File()],
    fingerprint: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
    skipped: Annotated[str, Form(max_length=60_000, pattern=r"^[0-9a-z,]*$")] = "",
    delete_missing: Annotated[bool, Form()] = False,
) -> SheetAppliedOut:
    """`skipped`: chaves das linhas desmarcadas, separadas por vírgula."""
    content = _read(file)
    try:
        with slot(gate, user_id, _WAITING):
            done = sheets.apply_sheet(
                repo,
                audit_repo,
                user_id,
                content,
                fingerprint=fingerprint,
                skipped=[key for key in skipped.split(",") if key],
                delete_missing=delete_missing,
            )
    except sheets.SheetChangedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    except ArithmeticError:
        raise _unprocessable("Valores do arquivo fora do intervalo aceito.") from None
    return SheetAppliedOut(updated=done.updated, created=done.created, deleted=done.deleted)
