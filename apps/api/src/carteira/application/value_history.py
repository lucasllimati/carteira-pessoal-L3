"""Série do valor da carteira no tempo para a tela de análise.

Junta o ledger salvo, as classes de cada ativo, os proventos e os fechamentos
públicos (cache global) e recalcula a série a cada pedido (`value_series`). Nada do
valor da pessoa é gravado (ADR 0006).

- Só com o opt-in de cotações a série usa preços: completa o cache com o que falta
  e usa a cotação de agora no último ponto. Sem o opt-in, nem o cache é lido (vale o
  custo): assim ninguém descobre, pela API, que ativos outra pessoa da instalação já
  consultou.
- A cotação de agora é buscada antes de gravar no cache, para a transação não ficar
  com linhas travadas esperando o provedor.
- Cada ativo conta na moeda dos lançamentos dele nessa moeda (um código vendido em
  reais e recomprado em dólares aparece nas duas séries).
- Ativo já vendido só precisa de preço até o último lançamento.
- O filtro de classe usa a classe atual de cada ativo (escolha da pessoa ou sugestão).
- Pontos: um por pregão nos últimos 5 anos (feriados saem pela falta de fechamento),
  uma sexta por semana antes disso e hoje.
- Limites: até `MAX_SERIES_MONTHS` meses (a série começa depois, se o ledger for
  mais antigo) e até `MAX_SERIES_TICKERS` ativos.
- Investimentos acompanhados pelo valor (renda fixa e outros) ficam fora: é a série
  "na bolsa".
- `load_contributions`: de onde veio o resultado de um período, por ativo e com a
  classe de cada um (`contributions`), com as mesmas fontes e a mesma regra de preço.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.allocation import resolve_classes
from carteira.application.price_history import PriceStore, closes_for
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.market import PriceHistoryProvider, QuoteProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.contribution import Contribution, contributions
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.value_history import (
    MAX_STALE_DAYS,
    ValuePoint,
    daily_start,
    series_points,
    value_series,
)

MAX_SERIES_MONTHS = 300
MAX_SERIES_TICKERS = 300


class TooManyAssetsError(DomainError):
    """Série pedida com mais ativos do que o limite."""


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
    max_stale_days: int | None = MAX_STALE_DAYS,
) -> list[ValuePoint]:
    """`max_stale_days=None` (rentabilidade): o último fechamento vale por mais velho
    que seja, sem cair para o custo (ADR 0015)."""
    every_entry = sources.ledger.list_ledger(user_id)
    first, last = _dates(every_entry, currency)
    classes = resolve_classes(((t, currency) for t in first), sources.assets.classes(user_id))
    chosen = {t for t in first if asset_class is None or classes[t] == asset_class}
    if not chosen:
        return []
    if len(chosen) > MAX_SERIES_TICKERS:
        raise TooManyAssetsError(
            f"A série aceita até {MAX_SERIES_TICKERS} ativos; filtre por classe."
        )
    # Só os lançamentos dos ativos da série: as posições de cada ponto não carregam o
    # resto do ledger (com milhares de pontos, isso pesaria na memória por nada).
    entries = [entry for entry in every_entry if entry.ticker in chosen]
    open_now = {
        ticker
        for ticker, position in build_portfolio(entries).positions.items()
        if ticker in chosen and position.total_cost.currency is currency
    }
    live = _live(sources.quotes, open_now, currency)
    oldest = YearMonth.from_date(today).shift(-MAX_SERIES_MONTHS).first_day()
    points = series_points(max(min(first[t] for t in chosen), oldest), today)
    closes = (
        closes_for(
            sources.prices,
            sources.history,
            {t: (currency, None if t in open_now else last[t]) for t in sorted(chosen)},
            points,
            today,
        )
        if sources.history is not None
        else {}
    )
    return value_series(
        entries,
        closes,
        _trading_days(points, closes, today),
        currency=currency,
        include=chosen.__contains__,
        income=[e for e in sources.income.list_events(user_id) if e.pay_date <= today],
        live=live,
        max_stale_days=max_stale_days,
    )


@dataclass(frozen=True, slots=True)
class AssetContribution:
    contribution: Contribution
    asset_class: AssetClass


def load_contributions(
    sources: Sources,
    user_id: uuid.UUID,
    *,
    currency: Currency,
    start: date | None,
    end: date,
    today: date,
) -> list[AssetContribution]:
    """Ganho de cada ativo da moeda entre o fim de `start` (ou do zero) e `end`.

    A cotação de agora só entra quando o período termina hoje.
    """
    every_entry = sources.ledger.list_ledger(user_id)
    first, last = _dates(every_entry, currency)
    if not first:
        return []
    if len(first) > MAX_SERIES_TICKERS:
        raise TooManyAssetsError(f"A conta aceita até {MAX_SERIES_TICKERS} ativos.")
    classes = resolve_classes(((t, currency) for t in first), sources.assets.classes(user_id))
    entries = [entry for entry in every_entry if entry.ticker in first]
    open_now = {
        ticker
        for ticker, position in build_portfolio(entries).positions.items()
        if ticker in first and position.total_cost.currency is currency
    }
    live = _live(sources.quotes, open_now, currency) if end >= today else {}
    points = [day for day in (start, end) if day is not None]
    closes = (
        closes_for(
            sources.prices,
            sources.history,
            {t: (currency, None if t in open_now else last[t]) for t in sorted(first)},
            points,
            today,
        )
        if sources.history is not None
        else {}
    )
    rows = contributions(
        entries,
        closes,
        start=start,
        end=min(end, today),
        currency=currency,
        include=first.__contains__,
        income=[e for e in sources.income.list_events(user_id) if e.pay_date <= today],
        live=live,
    )
    return [AssetContribution(row, classes[row.ticker]) for row in rows]


def _trading_days(
    points: list[date], closes: Mapping[str, Mapping[date, object]], today: date
) -> list[date]:
    """Tira os feriados da parte diária: dia útil em que nenhum ativo teve fechamento.
    Sem fechamentos (cotações desligadas), ficam os dias úteis; hoje fica sempre."""
    traded = {day for series in closes.values() for day in series}
    if not traded:
        return points
    # Só dentro da faixa com preço: antes do primeiro fechamento conhecido (ativo sem
    # histórico, provedor que falhou) e depois do último (pregão ainda não publicado),
    # os dias úteis ficam.
    first_daily, low, high = daily_start(today), min(traded), max(traded)
    return [
        day
        for day in points
        if day == today or day < first_daily or not low <= day <= high or day in traded
    ]


def _dates(
    entries: Iterable[LedgerEntry], currency: Currency
) -> tuple[dict[str, date], dict[str, date]]:
    """Primeira e última data de cada ativo com lançamentos nesta moeda."""
    first: dict[str, date] = {}
    last: dict[str, date] = {}
    for entry in entries:
        if isinstance(entry, Trade) and entry.unit_price.currency is currency:
            day = entry.trade_date
        elif isinstance(entry, CorporateEvent) and entry.currency is currency:
            day = entry.event_date
        else:
            continue
        first[entry.ticker] = min(first.get(entry.ticker, day), day)
        last[entry.ticker] = max(last.get(entry.ticker, day), day)
    return first, last


def _live(quotes: QuoteProvider | None, tickers: set[str], currency: Currency) -> dict[str, Money]:
    if quotes is None or not tickers:
        return {}
    found = quotes.get_quotes(dict.fromkeys(sorted(tickers), currency))
    return {
        ticker: quote.price for ticker, quote in found.items() if quote.price.currency is currency
    }
