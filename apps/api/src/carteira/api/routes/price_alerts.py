"""Gráfico com indicadores e alertas de preço (ADR 0062), com o header anti-CSRF.

- `GET /portfolio/price-chart?ticker=&currency=&days=&quotes=true`: fechamentos, médias, bandas
  e IFR de um ativo aberto na carteira em uso, acompanhado ou com alerta, e as negociações da
  pessoa no período. O dólar (`BRL=X`) está sempre disponível. Outro código = 404: o cache de
  preços não revela o que outros consultaram.
- `GET /portfolio/price-alerts?quotes=true`: os alertas e quais chegaram. Sem `quotes`, a lista
  vem sem preço e sem dizer quem chegou; nada sai.
- `POST` e `DELETE /portfolio/price-alerts`: alerta de outra pessoa = 404.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from enum import IntEnum
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.price_alerts import PriceAlertRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    PriceHistoryRepository,
    WatchlistRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    Today,
    audit,
    ledger,
    price_history,
    require_web_client,
    watchlist,
)
from carteira.api.formatting import plain
from carteira.api.report_gate import ReportGate, get_price_ranges_gate
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.api.routes.price_ranges import guarded
from carteira.application import price_alerts as cases
from carteira.application.price_history import closes_for
from carteira.application.price_ranges import fresh_tickers, open_tickers
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.market import PriceHistoryProvider, QuoteProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.technicals import WARM_UP_DAYS, technical_chart

router = APIRouter(tags=["carteira"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Watchlist = Annotated[WatchlistRepository, Depends(watchlist)]
Prices = Annotated[PriceHistoryRepository, Depends(price_history)]
Gate = Annotated[ReportGate, Depends(get_price_ranges_gate)]
History = Annotated[PriceHistoryProvider, Depends(get_history_provider)]
Money = Literal["BRL", "USD"]


class TechnicalDays(IntEnum):
    MONTH = 30
    QUARTER = 90
    HALF = 180
    YEAR = 365
    THREE_YEARS = 1095


class TechnicalPointOut(BaseModel):
    date: date
    close: str
    # Médias de 20, 50 e 200 pregões; nulas enquanto não há pregões suficientes.
    average_20: str | None
    average_50: str | None
    average_200: str | None
    # Bandas de Bollinger: a média de 20 mais e menos dois desvios.
    lower: str | None
    upper: str | None
    # IFR de 14 pregões, de 0 a 100.
    rsi: str | None


class ChartTradeOut(BaseModel):
    date: date
    side: TradeSide
    price: str


class PriceChartOut(BaseModel):
    ticker: str
    currency: Currency
    # Pregão em que o gráfico recomeçou por um salto de 30% ou mais (possível desdobramento).
    restarted_on: date | None
    points: list[TechnicalPointOut]
    trades: list[ChartTradeOut]


class PriceAlertIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=12)
    currency: Money
    direction: cases.Direction
    price: Decimal = Field(gt=0, max_digits=14, decimal_places=4)


class PriceAlertOut(BaseModel):
    id: uuid.UUID
    ticker: str
    currency: Currency
    direction: cases.Direction
    price: str
    price_now: str | None
    # O primeiro dia em que o preço chegou desde que o alerta existe.
    reached_on: date | None


def _two(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


@router.get("/portfolio/price-chart")
def price_chart(
    *,
    user_id: CurrentUserId,
    db: DbSession,
    gate: Gate,
    repo: Ledger,
    watch: Watchlist,
    prices: Prices,
    today: Today,
    history_provider: History,
    ticker: Annotated[str, Query(min_length=1, max_length=12)],
    currency: Money = "BRL",
    days: TechnicalDays = TechnicalDays.YEAR,
    quotes: Annotated[bool, Query(description="Busca preços (envia só o ticker)")] = False,
) -> PriceChartOut:
    money, code = Currency(currency), ticker.strip().upper()
    known = open_tickers(repo, user_id, money)
    known |= {row.ticker for row in watch.list_rows(user_id) if row.currency == currency}
    alerts = PriceAlertRepository(db).list_for(user_id)
    known |= {row.ticker for row in alerts if row.currency == currency}
    if money is Currency.BRL:
        known.add(cases.DOLLAR)  # igual para todo mundo: não diz nada de ninguém
    if code not in known:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "Este ativo não está na sua carteira nem na sua lista."
        )
    if not quotes:
        return PriceChartOut(ticker=code, currency=money, restarted_on=None, points=[], trades=[])
    asked = [today - timedelta(days=n) for n in range(days.value + WARM_UP_DAYS, 0, -1)]
    with guarded(gate, user_id, "O gráfico"):
        closes = closes_for(prices, history_provider, {code: (money, None)}, asked, today)
        fresh = fresh_tickers(prices, [code], money, today)
        chart = technical_chart(closes.get(code, {}) if code in fresh else {}, today, days.value)
    start = today - timedelta(days=days.value)
    return PriceChartOut(
        ticker=code,
        currency=money,
        restarted_on=chart.restarted_on,
        points=[
            TechnicalPointOut(
                date=point.day,
                close=plain(point.close),
                average_20=_two(point.averages[0]),
                average_50=_two(point.averages[1]),
                average_200=_two(point.averages[2]),
                lower=_two(point.lower),
                upper=_two(point.upper),
                rsi=None if point.rsi is None else f"{point.rsi:.1f}",
            )
            for point in chart.points
        ],
        trades=[
            ChartTradeOut(
                date=entry.trade_date, side=entry.side, price=plain(entry.unit_price.amount)
            )
            for entry in repo.list_ledger(user_id)
            if isinstance(entry, Trade)
            and entry.ticker == code
            and entry.trade_date >= (chart.restarted_on or start)
            and entry.unit_price.amount > 0
        ],
    )


@router.get("/portfolio/price-alerts")
def price_alerts(
    *,
    user_id: CurrentUserId,
    db: DbSession,
    prices: Prices,
    today: Today,
    quote_provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query(description="Busca cotações (envia só os tickers)")] = False,
) -> list[PriceAlertOut]:
    rows = PriceAlertRepository(db).list_for(user_id)
    found: list[cases.AlertView]
    if quotes and rows:
        assets = {(row.ticker, Currency(row.currency)) for row in rows}
        days = cases.closes_since(rows, today)
        # Só o que já está guardado: a lista não espera o histórico de ninguém.
        closes = {
            (ticker, money): prices.closes_between([(ticker, money)], days[0], days[-1]).get(
                ticker, {}
            )
            for ticker, money in assets
            if days
        }
        found = cases.see_alerts(rows, quote_provider.get_quotes(dict(assets)), closes, today)
    else:
        found = [cases.AlertView(row, None, None) for row in rows]
    return [
        PriceAlertOut(
            id=view.row.id,
            ticker=view.row.ticker,
            currency=Currency(view.row.currency),
            direction=cases.Direction(view.row.direction),
            price=plain(view.row.price),
            price_now=None if view.price_now is None else plain(view.price_now),
            reached_on=view.reached_on,
        )
        for view in found
    ]


def _context(
    db: DbSession,
    user_id: CurrentUserId,
    repo: Ledger,
    audit_repo: Annotated[AuditRepository, Depends(audit)],
) -> cases.Alerts:
    return cases.Alerts(PriceAlertRepository(db), repo, audit_repo, user_id)


Context = Annotated[cases.Alerts, Depends(_context)]


@router.post("/portfolio/price-alerts", status_code=status.HTTP_204_NO_CONTENT)
def add_alert(body: PriceAlertIn, ctx: Context) -> Response:
    try:
        cases.add_alert(ctx, body.ticker, Currency(body.currency), body.direction, body.price)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/portfolio/price-alerts/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(alert_id: uuid.UUID, ctx: Context) -> Response:
    try:
        cases.delete_alert(ctx, alert_id)
    except cases.AlertNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
