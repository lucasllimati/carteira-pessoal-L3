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
- `load_monthly_gains`: a mesma conta mês a mês, com uma leitura só dos lançamentos e dos preços.
- `load_snapshot`: a carteira numa data passada ao lado da de hoje (`compare_dates`).
"""

import uuid
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from types import MappingProxyType

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.allocation import load_classes, resolve_keys
from carteira.application.price_history import PriceStore, closes_for
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.market import PriceHistoryProvider, QuoteProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.contribution import Contribution, contributions, gain_above
from carteira.domain.portfolio.custom_classes import ClassKey
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.returns import monthly_index, rate_index
from carteira.domain.portfolio.snapshot import SnapshotRow, compare_dates
from carteira.domain.portfolio.value_history import (
    MAX_STALE_DAYS,
    ValuePoint,
    daily_start,
    series_points,
    value_series,
)

MAX_SERIES_MONTHS = 300
MAX_SERIES_TICKERS = 300
_NO_RATES: Mapping[date, Decimal] = MappingProxyType({})
_NO_IPCA: Mapping[YearMonth, Decimal] = MappingProxyType({})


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
    asset_class: ClassKey | None,
    today: date,
    max_stale_days: int | None = MAX_STALE_DAYS,
    ticker: str | None = None,
) -> list[ValuePoint]:
    """`max_stale_days=None` (rentabilidade): o último fechamento vale por mais velho
    que seja, sem cair para o custo (ADR 0015). Uma classe criada pela pessoa conta separada
    da classe-base dela, como em Posições (ADR 0035)."""
    every_entry = sources.ledger.list_ledger(user_id)
    first, last = _dates(every_entry, currency)
    classes = resolve_keys(((t, currency) for t in first), load_classes(sources.assets, user_id))
    chosen = {
        t
        for t in first
        if (asset_class is None or classes[t] == asset_class) and ticker in (None, t)
    }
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
    asset_class: ClassKey
    # Ganho acima do CDI e do IPCA, em dinheiro (nulo sem o índice).
    above_cdi: Decimal | None = None
    above_ipca: Decimal | None = None


def load_contributions(
    sources: Sources,
    user_id: uuid.UUID,
    *,
    currency: Currency,
    start: date | None,
    end: date,
    today: date,
    rates: Mapping[date, Decimal] = _NO_RATES,
    ipca: Mapping[YearMonth, Decimal] = _NO_IPCA,
) -> list[AssetContribution]:
    """Ganho de cada ativo da moeda entre o fim de `start` (ou do zero) e `end`, e quanto passou
    do CDI (`rates`) e do IPCA.

    A cotação de agora só entra quando o período termina hoje.
    """
    base = _load_base(
        sources,
        user_id,
        currency=currency,
        points=[day for day in (start, end) if day is not None],
        today=today,
        with_live=end >= today,
    )
    if base is None:
        return []
    rows = contributions(
        base.entries,
        base.closes,
        start=start,
        end=min(end, today),
        currency=currency,
        include=base.classes.__contains__,
        income=[e for e in sources.income.list_events(user_id) if e.pay_date <= today],
        live=base.live,
    )
    until = min(end, today)
    above_cdi = _above(rows, rates, rate_index, start, until)
    # Numa janela curta o IPCA dos meses dela ainda não saiu: contaria como inflação zero.
    published = start is None or any(month > YearMonth.from_date(start) for month in ipca)
    above_ipca = _above(rows, ipca if published else {}, monthly_index, start, until)
    return [
        AssetContribution(
            row, base.classes[row.ticker], above_cdi.get(row.ticker), above_ipca.get(row.ticker)
        )
        for row in rows
    ]


@dataclass(frozen=True, slots=True)
class MonthGains:
    month: YearMonth
    assets: list[AssetContribution]


def load_monthly_gains(
    sources: Sources, user_id: uuid.UUID, *, currency: Currency, months: int, today: date
) -> list[MonthGains]:
    """O ganho de cada ativo em cada um dos últimos `months` meses, o atual por último e só até
    hoje. Os meses antes do primeiro lançamento da moeda ficam de fora."""
    current = YearMonth.from_date(today)
    wanted = [current.shift(-back) for back in range(months - 1, -1, -1)]
    # O fim de cada mês é o começo do seguinte.
    edges = [wanted[0].shift(-1).last_day(), *(min(m.last_day(), today) for m in wanted)]
    base = _load_base(
        sources, user_id, currency=currency, points=edges, today=today, with_live=True
    )
    if base is None:
        return []
    income = [e for e in sources.income.list_events(user_id) if e.pay_date <= today]
    result = [
        MonthGains(
            month,
            [
                AssetContribution(row, base.classes[row.ticker])
                for row in contributions(
                    base.entries,
                    base.closes,
                    start=start,
                    end=end,
                    currency=currency,
                    include=base.classes.__contains__,
                    income=income,
                    live=base.live if end == today else {},
                )
            ],
        )
        for month, start, end in zip(wanted, edges, edges[1:], strict=False)
    ]
    first = next((i for i, item in enumerate(result) if item.assets), len(result))
    return result[first:]


def _above[K](
    rows: Sequence[Contribution],
    data: Mapping[K, Decimal],
    index: Callable[[Sequence[date], Mapping[K, Decimal]], Sequence[Decimal | None]],
    start: date | None,
    end: date,
) -> dict[str, Decimal | None]:
    if not data or not rows:
        return {}
    return gain_above(rows, lambda days: index(days, data), start=start, end=end)


@dataclass(frozen=True, slots=True)
class AssetSnapshot:
    row: SnapshotRow
    asset_class: ClassKey


def load_snapshot(
    sources: Sources, user_id: uuid.UUID, *, currency: Currency, day: date, today: date
) -> list[AssetSnapshot]:
    """Cada ativo da moeda no fim de `day` e hoje (`compare_dates`)."""
    base = _load_base(
        sources, user_id, currency=currency, points=[day, today], today=today, with_live=True
    )
    if base is None:
        return []
    rows = compare_dates(
        base.entries,
        base.closes,
        day=day,
        today=today,
        currency=currency,
        include=base.classes.__contains__,
        live=base.live,
    )
    return [AssetSnapshot(row, base.classes[row.ticker]) for row in rows]


@dataclass(frozen=True, slots=True)
class _Base:
    """Lançamentos dos ativos da moeda, com a classe, os fechamentos e a cotação deles."""

    entries: list[LedgerEntry]
    classes: dict[str, ClassKey]
    closes: dict[str, dict[date, Decimal]]
    live: dict[str, Money]


def _load_base(
    sources: Sources,
    user_id: uuid.UUID,
    *,
    currency: Currency,
    points: list[date],
    today: date,
    with_live: bool,
) -> _Base | None:
    """O que as contas entre duas datas leem; `None` sem lançamento na moeda."""
    every_entry = sources.ledger.list_ledger(user_id)
    first, last = _dates(every_entry, currency)
    if not first:
        return None
    if len(first) > MAX_SERIES_TICKERS:
        raise TooManyAssetsError(f"A conta aceita até {MAX_SERIES_TICKERS} ativos.")
    classes = resolve_keys(((t, currency) for t in first), load_classes(sources.assets, user_id))
    entries = [entry for entry in every_entry if entry.ticker in first]
    open_now = {
        ticker
        for ticker, position in build_portfolio(entries).positions.items()
        if ticker in first and position.total_cost.currency is currency
    }
    live = _live(sources.quotes, open_now, currency) if with_live else {}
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
    return _Base(entries, {t: classes[t] for t in first}, closes, live)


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
