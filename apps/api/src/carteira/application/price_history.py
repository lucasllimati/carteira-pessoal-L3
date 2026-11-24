"""Fechamentos públicos guardados para a série de valor (cache global, sem dado pessoal).

- O que se guarda: ticker, moeda, dia e fechamento. Nada diz de quem é o ativo,
  quantas cotas, quanto vale a carteira de alguém ou **quando** alguém comprou: a
  série de cada ativo é pedida inteira desde `HISTORY_START`, igual para todos
  (ADR 0006). Isso também evita completar o começo da série depois, quando um
  desdobramento posterior deixaria o ajuste do provedor pela metade.
- Busca só com o opt-in de cotações (`provider` não nulo) e só o que falta: o
  intervalo já pedido de cada ativo fica em `price_coverage`, então um buraco (dia
  sem pregão, ativo sem negociação) não é pedido de novo. Nunca o dia de hoje, que
  ainda não fechou (regra pipelines.md: dado fechado não é rebuscado).
- Dias recentes (até `SETTLE_DAYS` atrás) só contam como buscados até o último
  fechamento que veio: o provedor pode publicar o pregão de ontem com atraso.
- Ativo vendido só precisa de preço até a venda (`last`).
- Pedido que falhou não marca o intervalo: a próxima visita tenta de novo.
- Leitura: só os dias perto de cada ponto da série (`MAX_STALE_DAYS` antes).
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.value_history import MAX_STALE_DAYS

type Key = tuple[str, Currency]
HISTORY_START = date(2000, 1, 1)
SETTLE_DAYS = 3
_DAY = timedelta(days=1)


class PriceStore(Protocol):
    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]: ...

    def closes_on(
        self, keys: Iterable[Key], days: Iterable[date]
    ) -> dict[str, dict[date, Decimal]]: ...

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date] | None,
    ) -> None: ...


def closes_for(
    store: PriceStore,
    provider: PriceHistoryProvider | None,
    wanted: Mapping[str, tuple[Currency, date | None]],
    points: Sequence[date],
    today: date,
) -> dict[str, dict[date, Decimal]]:
    """Fechamentos perto de cada ponto, por ativo; com o provedor, completa o cache.

    `wanted`: ticker → (moeda, último dia em que o preço importa, ou `None` se a
    posição está aberta).
    """
    if not wanted:
        return {}
    if provider is not None:
        yesterday = today - _DAY
        ends = {
            ticker: (currency, yesterday if last is None else min(last, yesterday))
            for ticker, (currency, last) in wanted.items()
        }
        _fill(store, provider, ends, today)
    days = {
        point - timedelta(days=offset)
        for point in points
        for offset in range(MAX_STALE_DAYS + 1)
        if point - timedelta(days=offset) < today
    }
    keys = [(ticker, currency) for ticker, (currency, _) in wanted.items()]
    return store.closes_on(keys, sorted(days))


def _fill(
    store: PriceStore,
    provider: PriceHistoryProvider,
    ends: Mapping[str, tuple[Currency, date]],
    today: date,
) -> None:
    covered = store.coverages((ticker, currency) for ticker, (currency, _) in ends.items())
    heads: dict[str, tuple[Currency, date, date]] = {}
    tails: dict[str, tuple[Currency, date, date]] = {}
    for ticker, (currency, end) in ends.items():
        head, tail = _gaps(covered.get((ticker, currency)), end)
        if head is not None:
            heads[ticker] = (currency, *head)
        if tail is not None:
            tails[ticker] = (currency, *tail)
    settled = today - timedelta(days=SETTLE_DAYS)
    for requests in (heads, tails):
        if not requests:
            continue
        for ticker, prices in provider.daily_closes(requests).items():
            request = requests.get(ticker)
            if prices is None or request is None:
                continue
            currency, low, high = request
            kept = {day: close for day, close in prices.items() if low <= day <= high}
            store.save(ticker, currency, kept, _covered(low, high, kept, settled))


def _gaps(
    covered: tuple[date, date] | None, end: date
) -> tuple[tuple[date, date] | None, tuple[date, date] | None]:
    """O que falta desde `HISTORY_START` até `end`: a série inteira, ou o começo (de
    coberturas antigas) e o fim, cada um contíguo ao já pedido."""
    if end < HISTORY_START:
        return None, None
    if covered is None:
        return (HISTORY_START, end), None
    first, last = covered
    head = (HISTORY_START, min(end, first - _DAY)) if first > HISTORY_START else None
    tail = (max(HISTORY_START, last + _DAY), end) if last < end else None
    return head, tail


def _covered(
    low: date, high: date, kept: Mapping[date, Decimal], settled: date
) -> tuple[date, date] | None:
    """Até onde o pedido conta como feito: dias recentes só até o último que veio.

    Resposta vazia não marca nada: um vazio passageiro do provedor (ou um código digitado
    errado no formulário) não pode virar "sem dados" para sempre, para todo mundo."""
    if not kept:
        return None
    if high <= settled:
        return (low, high)
    top = min(high, max([settled, *kept]))
    return (low, top) if top >= low else None


def close_on(
    store: PriceStore,
    provider: PriceHistoryProvider,
    *,
    ticker: str,
    currency: Currency,
    day: date,
    today: date,
) -> tuple[date, Decimal] | None:
    """Fechamento público de `ticker` em `day`, ou do último pregão antes dele (feriado,
    fim de semana), até `MAX_STALE_DAYS` atrás. O de hoje ainda não fechou: vale o de
    ontem. Sempre com o provedor (só o código do ativo vai para fora).

    Só responde quando o cache cobre a data depois da busca (até os `SETTLE_DAYS` de
    atraso de publicação): se o provedor falhou, não devolve o que outra pessoa da
    instalação deixou no cache."""
    last_closed = min(day, today - _DAY)
    closes = closes_for(store, provider, {ticker: (currency, None)}, [last_closed], today)
    covered = store.coverages([(ticker, currency)]).get((ticker, currency))
    if covered is None or covered[1] < min(last_closed, today - timedelta(days=SETTLE_DAYS)):
        return None
    eligible = {d: c for d, c in closes.get(ticker, {}).items() if d <= last_closed}
    if not eligible:
        return None
    best = max(eligible)
    return best, eligible[best]
