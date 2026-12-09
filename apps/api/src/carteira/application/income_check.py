"""Conferência dos proventos lançados com o histórico do provedor (Yahoo, com opt-in).

Lê o ledger e os proventos da pessoa, pede ao provedor os proventos por ação dos
ativos dela (só os tickers saem da máquina) e devolve as diferenças para revisar
(`domain/income_check.py`). Nada é gravado nem alterado.
"""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta

from carteira.adapters.persistence.repositories import IncomeRepository, LedgerRepository
from carteira.application.income import list_income
from carteira.domain.calendar import YearMonth
from carteira.domain.income_check import (
    MAX_PAY_GAP_DAYS,
    CheckItem,
    ProviderDividend,
    check_ticker,
)
from carteira.domain.ledger import CorporateEvent, Trade
from carteira.domain.market import DividendHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.position import positions_at

MAX_MONTHS = 60
MAX_TICKERS = 100  # o mesmo teto de ativos por pedido do provedor


@dataclass(frozen=True, slots=True)
class IncomeCheck:
    start: date
    items: list[CheckItem]
    checked: list[str]  # ativos que o provedor respondeu
    failed: list[str]  # ativos sem resposta agora (rede, prazo): tentar de novo
    skipped: list[str]  # além do teto de ativos por conferência


def check_income(
    ledger: LedgerRepository,
    income_repo: IncomeRepository,
    user_id: uuid.UUID,
    provider: DividendHistoryProvider,
    *,
    today: date,
    months: int,
) -> IncomeCheck:
    months = max(1, min(months, MAX_MONTHS))
    start = YearMonth.from_date(today).shift(1 - months).first_day()
    lookback = start - timedelta(days=MAX_PAY_GAP_DAYS)
    entries = ledger.list_ledger(user_id)
    recorded = [
        view.event for view in list_income(income_repo, ledger, user_id) if view.origin != "auto"
    ]
    currencies: dict[str, Currency] = {}
    for entry in entries:
        if isinstance(entry, Trade):
            currencies.setdefault(entry.ticker, entry.unit_price.currency)
        elif isinstance(entry, CorporateEvent):
            currencies.setdefault(entry.ticker, entry.currency)
    for event in recorded:
        currencies.setdefault(event.ticker, event.amount.currency)
    tickers = sorted(currencies)
    wanted, skipped = tickers[:MAX_TICKERS], tickers[MAX_TICKERS:]
    requests = {t: (currencies[t], lookback, today) for t in wanted}
    found = provider.dividends(requests) if requests else {}
    answered = {t: found[t] for t in wanted if found.get(t) is not None}
    days = sorted(
        {ex - timedelta(days=1) for series in answered.values() for ex, _ in series or []}
    )
    pictures = positions_at(entries, days)
    held = dict(zip(days, pictures, strict=True))
    items: list[CheckItem] = []
    for ticker, series in answered.items():
        dividends = [ProviderDividend(ex, amount) for ex, amount in series or []]
        quantity_before = {
            d.ex_date: position.quantity
            for d in dividends
            if (position := held[d.ex_date - timedelta(days=1)].get(ticker)) is not None
        }
        items += check_ticker(
            ticker,
            currencies[ticker],
            dividends,
            quantity_before,
            [event for event in recorded if event.ticker == ticker and event.pay_date <= today],
            start=start,
        )
    items.sort(key=lambda i: (i.ex_date or i.pay_date or start, i.ticker, i.status.value))
    return IncomeCheck(
        start=start,
        items=items,
        checked=sorted(answered),
        failed=sorted(t for t in wanted if t not in answered),
        skipped=skipped,
    )
