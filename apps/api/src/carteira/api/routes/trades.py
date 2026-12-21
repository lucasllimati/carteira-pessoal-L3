"""Extrato de lançamentos e cadastro manual de compras e vendas.

Sempre do usuário da sessão. Lançamento de outra pessoa (ou id inválido) = 404.
Lançamento importado: editar corrige no lugar; excluir lembra a chave (reimportar não o
traz de volta). Excluir uma compra de que uma venda depende = 409.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.api.deps import CurrentUserId, audit, ledger, require_web_client
from carteira.api.formatting import money_out, plain
from carteira.application import trades
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money

router = APIRouter(prefix="/trades", tags=["lançamentos"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
_NOT_FOUND = "Lançamento não encontrado."


class TradeIn(BaseModel):
    trade_date: date
    ticker: str = Field(min_length=1, max_length=12)
    side: Literal["buy", "sell"]
    quantity: Decimal = Field(gt=0, max_digits=28, decimal_places=10)
    unit_price: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    fees: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=2)
    currency: Literal["BRL", "USD"] = "BRL"

    def to_trade(self) -> Trade:
        currency = Currency(self.currency)
        return Trade(
            trade_date=self.trade_date,
            ticker=self.ticker,
            side=TradeSide(self.side),
            quantity=self.quantity,
            unit_price=Money(self.unit_price, currency),
            fees=Money(self.fees, currency),
        )


class TradeOut(BaseModel):
    id: uuid.UUID
    trade_date: date
    ticker: str
    side: str
    quantity: str
    unit_price: str
    fees: str
    total: str
    currency: str
    source: Literal["manual", "import"]
    import_id: uuid.UUID | None
    import_file_name: str | None
    created_at: datetime
    edited_at: datetime | None  # linha do arquivo corrigida pela pessoa
    # Data da liquidação (extrato de Movimentação): corrigir a data a torna data do pregão.
    is_settlement_date: bool
    # Preço ou valor fora do padrão conferido na nota ("Confirmar" na central de avisos).
    checked_at: datetime | None = None


class CreatedOut(BaseModel):
    id: uuid.UUID


def _out(view: trades.TradeView) -> TradeOut:
    trade = view.trade
    return TradeOut(
        id=view.id,
        trade_date=trade.trade_date,
        ticker=trade.ticker,
        side=trade.side.value,
        quantity=plain(trade.quantity),
        unit_price=plain(trade.unit_price.amount),
        fees=money_out(trade.fees),
        total=money_out(view.total),
        currency=trade.unit_price.currency,
        source="import" if view.import_id else "manual",
        import_id=view.import_id,
        import_file_name=view.import_file_name,
        created_at=view.created_at,
        edited_at=view.edited_at,
        is_settlement_date=view.is_settlement_date,
        checked_at=view.checked_at,
    )


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None


def _domain_error(exc: DomainError) -> HTTPException:
    if isinstance(exc, trades.TradeNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    if isinstance(exc, trades.TradeInUseError):
        return HTTPException(status.HTTP_409_CONFLICT, str(exc))
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.get("")
def list_trades(user_id: CurrentUserId, repo: Ledger) -> list[TradeOut]:
    return [_out(view) for view in trades.list_trades(repo, user_id)]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_trade(
    body: TradeIn, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit
) -> CreatedOut:
    try:
        return CreatedOut(id=trades.create_trade(repo, audit_repo, user_id, body.to_trade()))
    except DomainError as exc:
        raise _domain_error(exc) from None


@router.put("/{trade_id}", dependencies=[Depends(require_web_client)])
def update_trade(
    trade_id: str, body: TradeIn, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit
) -> CreatedOut:
    parsed = _parse_id(trade_id)
    try:
        return CreatedOut(
            id=trades.update_trade(repo, audit_repo, user_id, parsed, body.to_trade())
        )
    except DomainError as exc:
        raise _domain_error(exc) from None


@router.post(
    "/{trade_id}/checked",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def check_trade(trade_id: str, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit) -> Response:
    """Conferida na nota: o aviso de preço ou valor fora do padrão some."""
    return _set_checked(trade_id, user_id, repo, audit_repo, checked=True)


@router.delete(
    "/{trade_id}/checked",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def uncheck_trade(
    trade_id: str, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit
) -> Response:
    return _set_checked(trade_id, user_id, repo, audit_repo, checked=False)


def _set_checked(
    trade_id: str,
    user_id: uuid.UUID,
    repo: LedgerRepository,
    audit_repo: AuditRepository,
    *,
    checked: bool,
) -> Response:
    parsed = _parse_id(trade_id)
    try:
        trades.set_checked(repo, audit_repo, user_id, parsed, checked=checked)
    except DomainError as exc:
        raise _domain_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{trade_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_trade(
    trade_id: str, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit
) -> Response:
    parsed = _parse_id(trade_id)
    try:
        trades.delete_trade(repo, audit_repo, user_id, parsed)
    except DomainError as exc:
        raise _domain_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
