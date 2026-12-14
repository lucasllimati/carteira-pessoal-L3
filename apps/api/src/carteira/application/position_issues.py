"""Central de inconsistências da carteira em uso (`domain/portfolio/issues.py`).

Custo a informar, custo zero e troca de código saem só do ledger. Os avisos de provento
(por cota sem cotas na data com, extrato que não bate; ADR 0023) cruzam o ledger com os
proventos da mesma carteira. O preço fora da curva
precisa dos fechamentos públicos: só com o opt-in de cotações (`history` não nulo),
pelo mesmo cache da série de valor (ADR 0006: vai só o código do ativo, a série inteira),
e só para negociações na parte diária do cache (últimos 5 anos), onde há o fechamento
do próprio dia.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.price_history import PriceStore, closes_for
from carteira.application.trades import list_trades
from carteira.application.value_history import MAX_SERIES_TICKERS
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.issues import (
    IncomeCheck,
    Issue,
    income_issues,
    position_issues,
    price_outliers,
)
from carteira.domain.portfolio.value_history import daily_start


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
    if history is None:
        return IssuesReport(items, prices_checked=False)
    first_daily = daily_start(today)
    views = [
        view
        for view in list_trades(ledger, user_id)
        if first_daily <= view.trade.trade_date < today
    ]
    wanted: dict[str, tuple[Currency, date | None]] = {}
    for view in views:
        currency, last = wanted.get(view.trade.ticker, (view.trade.unit_price.currency, None))
        day = view.trade.trade_date
        wanted[view.trade.ticker] = (currency, day if last is None else max(last, day))
    if len(wanted) > MAX_SERIES_TICKERS:
        return IssuesReport(items, prices_checked=False)
    closes = closes_for(prices, history, wanted, sorted({v.trade.trade_date for v in views}), today)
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
    outliers = price_outliers([(v.id, v.trade) for v in views], trusted, entries=entries)
    items += [IssueView(issue, trade_id) for trade_id, issue in outliers]
    return IssuesReport(items, prices_checked=True)
