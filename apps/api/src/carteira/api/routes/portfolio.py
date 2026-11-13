"""Prévia da carteira a partir de um arquivo (sem persistência).

Só é registrada fora de staging/prod (ver `create_app`): ainda não há login, e o
arquivo é processado em memória e descartado. Nada do conteúdo é logado.
"""

from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel

from carteira.adapters.connectors.template_csv.parser import TEMPLATE_HEADER
from carteira.application.portfolio_preview import UnsupportedFileTypeError, preview_portfolio
from carteira.domain.errors import DomainError
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.position import PortfolioState

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
_CENTS = Decimal("0.01")

TEMPLATE_CSV = "\n".join(
    [
        TEMPLATE_HEADER,
        "10/01/2026;ITSA4;compra;100;10,50;4,90;BRL",
        "05/03/2026;MXRF11;compra;50;9,80;0;BRL",
        "02/06/2026;ITSA4;venda;40;12,30;4,90;BRL",
        "15/04/2026;VOO;compra;0,5;480,25;0;USD",
    ]
)

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


class PositionOut(BaseModel):
    ticker: str
    quantity: str
    average_cost: str
    total_cost: str
    currency: str


class SaleOut(BaseModel):
    trade_date: date
    ticker: str
    quantity: str
    proceeds: str
    cost_basis: str
    profit: str
    currency: str


class LineErrorOut(BaseModel):
    line: int
    message: str


class CurrencySummaryOut(BaseModel):
    currency: str
    total_cost: str
    realized_profit: str


class PreviewOut(BaseModel):
    source: str
    trades_read: int
    errors: list[LineErrorOut]
    summary: list[CurrencySummaryOut]
    positions: list[PositionOut]
    realized: list[SaleOut]


def _summary(state: PortfolioState) -> list[CurrencySummaryOut]:
    """Totais por moeda (somas em Decimal no servidor; a web só exibe)."""
    costs: dict[Currency, Money] = {}
    profits: dict[Currency, Money] = {}
    for position in state.positions.values():
        currency = position.total_cost.currency
        costs[currency] = costs.get(currency, Money.zero(currency)) + position.total_cost
    for sale in state.realized:
        currency = sale.cost_basis.currency
        profits[currency] = profits.get(currency, Money.zero(currency)) + sale.profit
    return [
        CurrencySummaryOut(
            currency=currency,
            total_cost=_amount(costs.get(currency, Money.zero(currency))),
            realized_profit=_amount(profits.get(currency, Money.zero(currency))),
        )
        for currency in sorted(costs.keys() | profits.keys())
    ]


def _amount(money: Money) -> str:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return str(money.amount.quantize(_CENTS, rounding=ROUND_HALF_EVEN))


def _quantity(value: Decimal) -> str:
    return format(value.normalize(), "f")


@router.post("/preview")
def preview(file: Annotated[UploadFile, File()]) -> PreviewOut:
    # `def` (não async): o FastAPI roda no threadpool, então um arquivo pesado não
    # trava o event loop (nem o /health) enquanto é lido e calculado.
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que 2 MB.")
    try:
        result = preview_portfolio(file.filename or "", content)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores do arquivo fora do intervalo aceito."
        ) from None

    positions = sorted(result.state.positions.values(), key=lambda p: p.ticker)
    return PreviewOut(
        source=result.source,
        trades_read=result.trades_read,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
        summary=_summary(result.state),
        positions=[
            PositionOut(
                ticker=p.ticker,
                quantity=_quantity(p.quantity),
                average_cost=_amount(p.average_cost),
                total_cost=_amount(p.total_cost),
                currency=p.total_cost.currency,
            )
            for p in positions
        ],
        realized=[
            SaleOut(
                trade_date=s.trade_date,
                ticker=s.ticker,
                quantity=_quantity(s.quantity),
                proceeds=_amount(s.proceeds),
                cost_basis=_amount(s.cost_basis),
                profit=_amount(s.profit),
                currency=s.cost_basis.currency,
            )
            for s in result.state.realized
        ],
    )


@router.get("/template.csv")
def template() -> Response:
    return Response(
        content=TEMPLATE_CSV + "\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modelo-carteira.csv"'},
    )
