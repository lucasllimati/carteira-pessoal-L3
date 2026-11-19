"""Série do valor da carteira no tempo para a tela de análise.

Junta o ledger salvo, as classes de cada ativo, os proventos e os fechamentos
públicos (cache global) e recalcula a série a cada pedido (`value_series`). Com o
opt-in de cotações, completa o cache com o que falta e usa a cotação de agora no
último ponto. Nada do valor da pessoa é gravado (ADR 0006).

O filtro de classe usa a classe atual de cada ativo (escolha da pessoa ou sugestão).
Investimentos acompanhados pelo valor (renda fixa e outros) ficam fora: é a série
"na bolsa".
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.allocation import resolve_classes
from carteira.application.price_history import PriceStore, closes_for
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.market import PriceHistoryProvider, QuoteProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.value_history import ValuePoint, month_end_points, value_series


@dataclass(frozen=True, slots=True)
class Sources:
    """Repositórios e provedores (os provedores só com o opt-in de cotações)."""

    ledger: LedgerRepository
    assets: AssetRepository
    income: IncomeRepository
    prices: PriceStore
    history: PriceHistoryProvider | None = None
    quotes: QuoteProvider | None = None


def load_value_history(
    sources: Sources,
    user_id: uuid.UUID,
    *,
    currency: Currency,
    asset_class: AssetClass | None,
    today: date,
) -> list[ValuePoint]:
    entries = sources.ledger.list_ledger(user_id)
    currencies, first = _assets(entries)
    classes = resolve_classes(currencies.items(), sources.assets.classes(user_id))

    def include(ticker: str) -> bool:
        if currencies.get(ticker) is not currency:
            return False
        return asset_class is None or classes[ticker] == asset_class

    chosen = [ticker for ticker in currencies if include(ticker)]
    if not chosen:
        return []
    closes = closes_for(
        sources.prices, sources.history, {t: (currency, first[t]) for t in chosen}, today
    )
    return value_series(
        entries,
        closes,
        month_end_points(min(first[t] for t in chosen), today),
        currency=currency,
        include=include,
        income=[e for e in sources.income.list_events(user_id) if e.pay_date <= today],
        live=_live(sources.quotes, entries, include, currency),
    )


def _assets(entries: list[LedgerEntry]) -> tuple[dict[str, Currency], dict[str, date]]:
    """Moeda (a do lançamento mais recente) e primeira data de cada ativo."""
    currencies: dict[str, Currency] = {}
    first: dict[str, date] = {}
    for entry in sorted(entries, key=_day):
        if isinstance(entry, Trade):
            currencies[entry.ticker] = entry.unit_price.currency
        elif isinstance(entry, CorporateEvent):
            currencies[entry.ticker] = entry.currency
        else:
            continue
        first.setdefault(entry.ticker, _day(entry))
    return currencies, first


def _day(entry: LedgerEntry) -> date:
    if isinstance(entry, Trade):
        return entry.trade_date
    if isinstance(entry, CorporateEvent):
        return entry.event_date
    return entry.ex_date


def _live(
    quotes: QuoteProvider | None,
    entries: list[LedgerEntry],
    include: Callable[[str], bool],
    currency: Currency,
) -> dict[str, Money]:
    if quotes is None:
        return {}
    open_now = [t for t in build_portfolio(entries).positions if include(t)]
    if not open_now:
        return {}
    found = quotes.get_quotes(dict.fromkeys(open_now, currency))
    return {
        ticker: quote.price for ticker, quote in found.items() if quote.price.currency is currency
    }
