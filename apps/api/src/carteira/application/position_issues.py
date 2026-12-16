"""Central de inconsistências da carteira em uso (`domain/portfolio/issues.py`).

Custo a informar, custo zero e troca de código saem só do ledger. Os avisos de provento
(por cota sem cotas na data com, extrato que não bate; ADR 0023) cruzam o ledger com os
proventos da mesma carteira. O preço fora da curva
precisa dos fechamentos públicos: só com o opt-in de cotações (`history` não nulo),
pelo mesmo cache da série de valor (ADR 0006: vai só o código do ativo, a série inteira).
Nos últimos 5 anos a comparação é com o fechamento do próprio dia; antes disso o cache é
semanal, então vale o último fechamento até `OLD_CLOSE_DAYS` antes, com folga maior. O valor
fora do padrão compara as negociações entre si e vale sem cotação.
"""

import uuid
from bisect import bisect_right
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.price_history import HISTORY_START, PriceStore, closes_for
from carteira.application.trades import TradeView, list_trades
from carteira.application.value_history import MAX_SERIES_TICKERS
from carteira.domain.ledger import Trade
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.issues import (
    OLD_TOLERANCE,
    IncomeCheck,
    Issue,
    income_issues,
    position_issues,
    price_outliers,
    value_outliers,
)
from carteira.domain.portfolio.value_history import daily_start

OLD_CLOSE_DAYS = timedelta(days=10)


@dataclass(frozen=True, slots=True)
class IssueView:
    issue: Issue
    trade_id: uuid.UUID | None = None  # preço fora da curva: a negociação a corrigir
    income_id: uuid.UUID | None = None  # aviso de provento: o provento a conferir


@dataclass(frozen=True, slots=True)
class IssuesReport:
    items: list[IssueView]
    prices_checked: bool  # os preços foram comparados com os fechamentos


def load_issues(
    ledger: LedgerRepository,
    prices: PriceStore,
    history: PriceHistoryProvider | None,
    user_id: uuid.UUID,
    *,
    today: date,
) -> IssuesReport:
    entries = ledger.list_ledger(user_id)
    items = [IssueView(issue) for issue in position_issues(entries)]
    checks = [
        IncomeCheck(
            id=row.id,
            ticker=row.ticker,
            pay_date=row.pay_date,
            ex_date=row.ex_date,
            quantity=row.quantity,
            per_share=row.per_share is not None,
            imported=row.import_id is not None,
        )
        for row in ledger.income().check_rows(user_id)
    ]
    items += [
        IssueView(issue, income_id=row_id) for row_id, issue in income_issues(entries, checks)
    ]
    every = list_trades(ledger, user_id)
    sizes = [IssueView(issue, row_id) for row_id, issue in value_outliers(_pairs(every))]
    if history is None:
        return IssuesReport(items + sizes, prices_checked=False)
    first_daily = daily_start(today)
    views = [view for view in every if HISTORY_START <= view.trade.trade_date < today]
    wanted: dict[str, tuple[Currency, date | None]] = {}
    for view in views:
        currency, last = wanted.get(view.trade.ticker, (view.trade.unit_price.currency, None))
        day = view.trade.trade_date
        wanted[view.trade.ticker] = (currency, day if last is None else max(last, day))
    if len(wanted) > MAX_SERIES_TICKERS:
        return IssuesReport(items + sizes, prices_checked=False)
    recent = [view for view in views if view.trade.trade_date >= first_daily]
    old = [view for view in views if view.trade.trade_date < first_daily]
    closes = closes_for(
        prices, history, wanted, sorted({v.trade.trade_date for v in recent}), today
    )
    # Só o que o cache cobre de fato: se a busca falhou agora, um fechamento guardado
    # antes revelaria que outra pessoa já consultou esse código (como em `close_on`).
    covered = prices.coverages((ticker, currency) for ticker, (currency, _) in wanted.items())
    trusted: dict[str, dict[date, Decimal]] = {}
    for ticker, series in closes.items():
        span = covered.get((ticker, wanted[ticker][0])) if ticker in wanted else None
        if span is not None:
            trusted[ticker] = {
                day: close for day, close in series.items() if span[0] <= day <= span[1]
            }
    outliers = price_outliers(_pairs(recent), trusted, entries=entries)
    outliers += price_outliers(
        _pairs(old),
        _old_closes(prices, old, covered, first_daily),
        entries=entries,
        tolerance=OLD_TOLERANCE,
    )
    # O preço errado já explica o valor alto: um aviso por negociação.
    priced = {trade_id for trade_id, _ in outliers}
    items += [IssueView(issue, trade_id) for trade_id, issue in outliers]
    items += [view for view in sizes if view.trade_id not in priced]
    return IssuesReport(items, prices_checked=True)


def _pairs(views: Iterable[TradeView]) -> list[tuple[uuid.UUID, Trade]]:
    return [(view.id, view.trade) for view in views]


def _old_closes(
    prices: PriceStore,
    views: Sequence[TradeView],
    covered: Mapping[tuple[str, Currency], tuple[date, date]],
    first_daily: date,
) -> dict[str, dict[date, Decimal]]:
    """O último fechamento antes de cada negociação antiga, na parte semanal do cache."""
    if not views:
        return {}
    keys = {(view.trade.ticker, view.trade.unit_price.currency) for view in views}
    start = min(view.trade.trade_date for view in views) - OLD_CLOSE_DAYS
    series = prices.closes_between(keys, start, first_daily)
    days = {ticker: sorted(closes) for ticker, closes in series.items()}
    result: dict[str, dict[date, Decimal]] = {}
    for view in views:
        ticker, day = view.trade.ticker, view.trade.trade_date
        span = covered.get((ticker, view.trade.unit_price.currency))
        if span is None or not span[0] <= day <= span[1]:
            continue
        index = bisect_right(days.get(ticker, []), day)
        if index and days[ticker][index - 1] >= day - OLD_CLOSE_DAYS:
            result.setdefault(ticker, {})[day] = series[ticker][days[ticker][index - 1]]
    return result
