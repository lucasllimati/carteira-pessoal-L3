"""E se eu não tivesse vendido? (ideia A5).

- `GET /portfolio/unsold`: cada venda da carteira em uso contra o valor de hoje das mesmas
  ações, com os proventos perdidos. Só leitura e só pelo clique, com o header anti-CSRF; o
  banco não fica preso durante as consultas. Divide a trava da conferência de proventos (o
  mesmo provedor): uma por pessoa.
"""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.api.deps import (
    PortfolioHeader,
    Today,
    get_session_factory,
    logged_in_user_id,
    require_web_client,
    resolve_portfolio,
)
from carteira.api.formatting import money_out, plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_income_check_gate
from carteira.api.routes.corporate_events import get_split_provider
from carteira.api.routes.income import get_dividend_provider
from carteira.api.routes.portfolio import get_quote_provider
from carteira.application.unsold import compare, recent_sales
from carteira.domain.errors import DomainError
from carteira.domain.market import DividendHistoryProvider, QuoteProvider, SplitHistoryProvider

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])


class UnsoldOut(BaseModel):
    trade_date: date
    ticker: str
    currency: str
    quantity: str
    proceeds: str
    quantity_now: str  # com os desdobramentos depois da venda
    value_now: str
    income: str  # proventos com data-ex depois da venda, brutos
    difference: str  # positivo: ter ficado renderia mais


class UnsoldReportOut(BaseModel):
    items: list[UnsoldOut]
    missing: list[str]
    left_out: int


@router.get("/portfolio/unsold")
def unsold(  # noqa: PLR0917 - sessão, provedores, trava e data injetados
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    quotes: Annotated[QuoteProvider, Depends(get_quote_provider)],
    dividends: Annotated[DividendHistoryProvider, Depends(get_dividend_provider)],
    splits: Annotated[SplitHistoryProvider, Depends(get_split_provider)],
    gate: Annotated[ReportGate, Depends(get_income_check_gate)],
    today: Today,
    x_carteira_portfolio: PortfolioHeader = None,
) -> UnsoldReportOut:
    try:
        with gate.slot(user_id):
            with transaction(factory) as session:
                portfolio_id = resolve_portfolio(
                    PortfolioRepository(session), user_id, x_carteira_portfolio
                )
                recent = recent_sales(LedgerRepository(session, portfolio_id), user_id)
            found = compare(recent.sales, quotes, dividends, splits, today=today)
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Já há uma busca rodando. Espere ela terminar."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível comparar as vendas com os dados salvos.",
        ) from None
    return UnsoldReportOut(
        items=[
            UnsoldOut(
                trade_date=item.sale.trade_date,
                ticker=item.sale.ticker,
                currency=item.sale.proceeds.currency.value,
                quantity=plain(item.sale.quantity),
                proceeds=money_out(item.sale.proceeds),
                quantity_now=plain(item.quantity_now),
                value_now=money_out(item.value_now),
                income=money_out(item.income),
                difference=money_out(item.difference),
            )
            for item in found.items
        ],
        missing=found.missing,
        left_out=recent.left_out,
    )
