"""Planilha da carteira: baixar, conferir a editada e gravar (compras, vendas e proventos).

Sempre da pessoa da sessão e da carteira do header. `POST /trades/sheet/preview` não grava
nada; `POST /trades/sheet` exige a impressão digital do que foi conferido (409 se mudou).
"""

from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.portfolio_sheet.income import SheetIncome
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.api.deps import CurrentUserId, audit, ledger, require_web_client
from carteira.api.formatting import cents, money_out, plain
from carteira.api.note_upload import slot
from carteira.api.report_gate import ReportGate, get_sheet_gate
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES, LineErrorOut
from carteira.application import portfolio_sheet as sheets
from carteira.application.income_sheet import IncomeChange, IncomePlan, derived_ignored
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


class SheetIncomeOut(BaseModel):
    pay_date: date
    ex_date: date | None
    ticker: str
    kind: str
    per_share: str | None
    amount: str | None  # `None` em quem é por cota: sai da posição, ao gravar
    quantity: str | None
    currency: str


class IncomeChangeOut(BaseModel):
    key: str
    line: int | None
    before: SheetIncomeOut | None
    after: SheetIncomeOut | None


class IncomeGroupOut(BaseModel):
    total: int
    items: list[IncomeChangeOut]


class IncomePreviewOut(BaseModel):
    updates: IncomeGroupOut
    creates: IncomeGroupOut
    missing: IncomeGroupOut
    unchanged: int
    unknown_ids: int
    can_delete_missing: bool
    errors: list[LineErrorOut]
    error_total: int
    derived_ignored: int  # por cota com quantidade ou total mudados, que não são usados


class SheetPreviewOut(BaseModel):
    fingerprint: str
    income: IncomePreviewOut | None  # `None`: a planilha não tem a aba de proventos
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
    income_updated: int
    income_created: int
    income_deleted: int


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


def _group(changes: tuple[sheets.TradeChange, ...]) -> SheetGroupOut:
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


def _income_out(income: SheetIncome | None) -> SheetIncomeOut | None:
    if income is None:
        return None
    return SheetIncomeOut(
        pay_date=income.pay_date,
        ex_date=income.ex_date,
        ticker=income.ticker,
        kind=income.kind.value,
        per_share=plain(income.per_share) if income.per_share is not None else None,
        amount=cents(income.amount) if income.amount is not None else None,
        quantity=plain(income.quantity) if income.quantity is not None else None,
        currency=income.currency,
    )


def _income_group(changes: tuple[IncomeChange, ...]) -> IncomeGroupOut:
    return IncomeGroupOut(
        total=len(changes),
        items=[
            IncomeChangeOut(
                key=change.key,
                line=change.line,
                before=_income_out(change.before),
                after=_income_out(change.after),
            )
            for change in changes[:MAX_LISTED]
        ],
    )


def _errors_out(errors: tuple[ParseError, ...]) -> list[LineErrorOut]:
    return [LineErrorOut(line=e.line, message=e.message) for e in errors]


def _income_preview(plan: IncomePlan | None) -> IncomePreviewOut | None:
    if plan is None:
        return None
    return IncomePreviewOut(
        updates=_income_group(plan.updates),
        creates=_income_group(plan.creates),
        missing=_income_group(plan.missing),
        unchanged=plan.unchanged,
        unknown_ids=plan.unknown_ids,
        can_delete_missing=plan.can_delete_missing,
        errors=_errors_out(plan.errors),
        error_total=plan.error_total,
        derived_ignored=derived_ignored(plan),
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
    kind = "carteira" if file_format == "xlsx" else "compras-e-vendas"
    name = f"{kind}-{datetime.now(UTC).date().isoformat()}.{file_format}"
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
    trades = plan.trades
    return SheetPreviewOut(
        fingerprint=plan.fingerprint,
        income=_income_preview(plan.income),
        updates=_group(trades.updates),
        creates=_group(trades.creates),
        missing=_group(trades.missing),
        unchanged=trades.unchanged,
        unknown_ids=trades.unknown_ids,
        can_delete_missing=trades.can_delete_missing,
        errors=_errors_out(trades.errors),
        error_total=trades.error_total,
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
    delete_missing_income: Annotated[bool, Form()] = False,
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
                delete_missing_income=delete_missing_income,
            )
    except sheets.SheetChangedError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    except ArithmeticError:
        raise _unprocessable("Valores do arquivo fora do intervalo aceito.") from None
    return SheetAppliedOut(
        updated=done.trades.updated,
        created=done.trades.created,
        deleted=done.trades.deleted,
        income_updated=done.income.updated,
        income_created=done.income.created,
        income_deleted=done.income.deleted,
    )
