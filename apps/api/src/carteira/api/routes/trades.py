"""Extrato de lançamentos e cadastro manual de compras e vendas.

Sempre do usuário da sessão. Lançamento de outra pessoa (ou id inválido) = 404.
Lançamento importado: editar corrige no lugar; excluir lembra a chave (reimportar não o
traz de volta). Excluir uma compra de que uma venda depende = 409.

Venda maior que a posição = 422, a menos que `accept_shortfall` venha junto: a pessoa viu o
aviso e quis gravar para corrigir depois (a central de inconsistências cobra a compra que
falta). `PUT /trades/institution` põe a mesma corretora em vários lançamentos.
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
MAX_BROKER_ROWS = 5_000


class TradeIn(BaseModel):
    trade_date: date
    ticker: str = Field(min_length=1, max_length=12)
    side: Literal["buy", "sell"]
    quantity: Decimal = Field(gt=0, max_digits=28, decimal_places=10)
    unit_price: Decimal = Field(ge=0, max_digits=20, decimal_places=8)
    fees: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=2)
    currency: Literal["BRL", "USD"] = "BRL"
    # Corretora ou banco: só o nome. Na edição, campo ausente mantém a que está salva.
    institution: str | None = Field(default=None, max_length=200)
    accept_shortfall: bool = False  # gravar mesmo com venda maior que a posição

    def to_trade(self) -> Trade:
        currency = Currency(self.currency)
        return Trade(
            trade_date=self.trade_date,
            ticker=self.ticker,
            side=TradeSide(self.side),
            quantity=self.quantity,
            unit_price=Money(self.unit_price, currency),
            fees=Money(self.fees, currency),
            institution=self.institution,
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
    institution: str | None
    # Venda lançada mesmo maior que a posição (para corrigir depois).
    accepts_shortfall: bool


class CreatedOut(BaseModel):
    id: uuid.UUID


class BrokerIn(BaseModel):
    trade_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_BROKER_ROWS)
    institution: str | None = Field(max_length=200)  # nulo ou vazio tira a corretora


class BrokerOut(BaseModel):
    updated: int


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
        institution=trade.institution,
        accepts_shortfall=trade.accepts_shortfall,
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
        return CreatedOut(
            id=trades.create_trade(
                repo, audit_repo, user_id, body.to_trade(), accept_shortfall=body.accept_shortfall
            )
        )
    except DomainError as exc:
        raise _domain_error(exc) from None


@router.put("/institution", dependencies=[Depends(require_web_client)])
def set_broker(
    body: BrokerIn, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit
) -> BrokerOut:
    """A mesma corretora em vários lançamentos; um id de outra pessoa = 404 e nada muda."""
    try:
        changed = trades.set_broker(repo, audit_repo, user_id, body.trade_ids, body.institution)
    except DomainError as exc:
        raise _domain_error(exc) from None
    return BrokerOut(updated=changed)


class LoanIn(BaseModel):
    sale_id: uuid.UUID | None = None  # nulo: as ações saíram sem preço, só a volta entrou
    purchase_id: uuid.UUID


@router.post(
    "/loan",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def drop_loan(body: LoanIn, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit) -> Response:
    """ "É empréstimo": tira a venda e a compra que eram a mesma ação saindo e voltando, ou
    só a compra, quando a saída veio sem preço no extrato."""
    try:
        trades.drop_loan(repo, audit_repo, user_id, body.sale_id, body.purchase_id)
    except DomainError as exc:
        raise _domain_error(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/{trade_id}", dependencies=[Depends(require_web_client)])
def update_trade(
    trade_id: str, body: TradeIn, user_id: CurrentUserId, repo: Ledger, audit_repo: Audit
) -> CreatedOut:
    parsed = _parse_id(trade_id)
    try:
        return CreatedOut(
            id=trades.update_trade(
                repo,
                audit_repo,
                user_id,
                parsed,
                body.to_trade(),
                accept_shortfall=body.accept_shortfall,
                keep_broker="institution" not in body.model_fields_set,
            )
        )
    except DomainError as exc:
        raise _domain_error(exc) from None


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
