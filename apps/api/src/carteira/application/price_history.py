"""Fechamentos públicos guardados para a série de valor (cache global, sem dado pessoal).

- O que se guarda: ticker, moeda, dia e fechamento. Nada diz de quem é o ativo,
  quantas cotas ou quanto vale a carteira de alguém (ADR 0006).
- Busca só com o opt-in de cotações (`provider` não nulo) e só o que falta: o
  intervalo já pedido de cada ativo fica em `price_coverage`, então um buraco (dia
  sem pregão, ativo sem negociação) não é pedido de novo. Nunca o dia de hoje, que
  ainda não fechou (regra pipelines.md: dado fechado não é rebuscado).
- Começa `MAX_STALE_DAYS` antes da primeira negociação, para o primeiro ponto da
  série ter um fechamento de referência.
- Pedido que falhou não marca o intervalo: a próxima visita tenta de novo.
"""

from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.value_history import MAX_STALE_DAYS

type Key = tuple[str, Currency]
_MARGIN = timedelta(days=MAX_STALE_DAYS)
_DAY = timedelta(days=1)


class PriceStore(Protocol):
    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]: ...

    def closes(
        self, keys: Iterable[Key], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]: ...

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date],
    ) -> None: ...


def closes_for(
    store: PriceStore,
    provider: PriceHistoryProvider | None,
    wanted: Mapping[str, tuple[Currency, date]],
    today: date,
) -> dict[str, dict[date, Decimal]]:
    """Fechamentos de cada ativo desde (primeira negociação menos a margem) até ontem."""
    end = today - _DAY
    starts = {ticker: (currency, first - _MARGIN) for ticker, (currency, first) in wanted.items()}
    if not starts:
        return {}
    if provider is not None:
        _fill(store, provider, starts, end)
    earliest = min(start for _, start in starts.values())
    keys = [(ticker, currency) for ticker, (currency, _) in starts.items()]
    return store.closes(keys, earliest, end) if earliest <= end else {}


def _fill(
    store: PriceStore,
    provider: PriceHistoryProvider,
    starts: Mapping[str, tuple[Currency, date]],
    end: date,
) -> None:
    covered = store.coverages((ticker, currency) for ticker, (currency, _) in starts.items())
    requests: dict[str, tuple[Currency, date, date]] = {}
    for ticker, (currency, start) in starts.items():
        gap = _gap(covered.get((ticker, currency)), start, end)
        if gap is not None:
            requests[ticker] = (currency, *gap)
    if not requests:
        return
    for ticker, prices in provider.daily_closes(requests).items():
        request = requests.get(ticker)
        if prices is None or request is None:
            continue
        currency, low, high = request
        kept = {day: close for day, close in prices.items() if low <= day <= high}
        store.save(ticker, currency, kept, (low, high))


def _gap(covered: tuple[date, date] | None, start: date, end: date) -> tuple[date, date] | None:
    """O que falta pedir (contíguo ao já pedido, para a cobertura continuar inteira)."""
    if start > end:
        return None
    if covered is None:
        return (start, end)
    first, last = covered
    head, tail = start < first, last < end
    if head and tail:
        return (start, end)
    if head:
        return (start, first - _DAY)
    if tail:
        return (last + _DAY, end)
    return None
