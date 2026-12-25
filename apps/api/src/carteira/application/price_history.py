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
- Resposta vazia (ativo deslistado, código errado) também não marca, mas fica lembrada
  na memória do processo até o fim do dia (`EMPTY_ANSWERS`, só ticker e moeda): não é
  pedida de novo a cada tela. Vale só quando o intervalo inclui dias já publicados; o
  vazio dos últimos `SETTLE_DAYS` é atraso do provedor, fim de semana ou feriado, e só é
  pedido de novo depois de `RETRY_SECONDS` (`RECENT_ANSWERS`): sem isso, no fim de semana
  cada tela esperava o provedor responder por todos os ativos. O preço
  de um dia pedido no formulário (`close_on`) não usa nem grava esse cache: ali a
  pessoa pede de propósito, e um código novo ou corrigido precisa de resposta na hora.
- Leitura: a parte diária da série (últimos 5 anos) num intervalo só; a parte semanal,
  só o último fechamento até cada ponto (`MAX_STALE_DAYS` antes), no máximo uma linha
  por ponto e ativo: nunca o histórico inteiro de cada ativo. Poucos pontos diários
  (até `SPARSE_POINTS`, como as datas das negociações) também vão ponto a ponto: o
  intervalo entre o primeiro e o último leria anos de dias para usar meia dúzia (DE-3).
- Gravação: na API, cada ativo é gravado e confirmado numa transação própria (o
  `PriceHistoryRepository` com `writer`, DE-4), nunca na transação de quem pediu.
"""

import time
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.value_history import MAX_STALE_DAYS, daily_start

type Key = tuple[str, Currency]
HISTORY_START = date(2000, 1, 1)
SETTLE_DAYS = 3
SPARSE_POINTS = 60  # até isto, os pontos diários são lidos um a um, não num intervalo
_DAY = timedelta(days=1)
# Ativo e moeda cuja resposta veio vazia, com o dia em que veio (cache negativo de um dia).
EMPTY_ANSWERS: dict[Key, date] = {}
RETRY_SECONDS = 30 * 60
# Ativo e moeda cujo fim ainda não foi publicado: até que dia se pediu e quando.
RECENT_ANSWERS: dict[Key, tuple[date, float]] = {}


class PriceStore(Protocol):
    def coverages(self, keys: Iterable[Key]) -> dict[Key, tuple[date, date]]: ...

    def closes_between(
        self, keys: Iterable[Key], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]: ...

    def last_closes_at(
        self, keys: Iterable[Key], points: Iterable[date], max_stale_days: int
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
    *,
    remember_empty: bool = True,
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
        _fill(store, provider, ends, today, remember_empty=remember_empty)
    keys = [(ticker, currency) for ticker, (currency, _) in wanted.items()]
    first_daily = daily_start(today)
    daily = [point for point in points if point >= first_daily]
    weekly = [point for point in points if point < first_daily]
    if len(daily) <= SPARSE_POINTS:
        weekly, daily = weekly + daily, []
    closes: dict[str, dict[date, Decimal]] = {ticker: {} for ticker in wanted}
    parts: list[dict[str, dict[date, Decimal]]] = []
    if daily:
        start = min(daily) - timedelta(days=MAX_STALE_DAYS)
        parts.append(store.closes_between(keys, start, min(max(daily), today - _DAY)))
    if weekly:
        parts.append(store.last_closes_at(keys, weekly, MAX_STALE_DAYS))
    for part in parts:
        for ticker, series in part.items():
            closes.setdefault(ticker, {}).update(series)
    return closes


def _fill(
    store: PriceStore,
    provider: PriceHistoryProvider,
    ends: Mapping[str, tuple[Currency, date]],
    today: date,
    *,
    remember_empty: bool,
) -> None:
    if remember_empty:
        for key in [key for key, day in EMPTY_ANSWERS.items() if day != today]:
            EMPTY_ANSWERS.pop(key, None)
        ends = {
            ticker: value
            for ticker, value in ends.items()
            if EMPTY_ANSWERS.get((ticker, value[0])) != today
        }
    covered = store.coverages((ticker, currency) for ticker, (currency, _) in ends.items())
    heads: dict[str, tuple[Currency, date, date]] = {}
    tails: dict[str, tuple[Currency, date, date]] = {}
    for ticker, (currency, end) in ends.items():
        head, tail = _gaps(covered.get((ticker, currency)), end)
        if head is not None:
            heads[ticker] = (currency, *head)
        if tail is not None and not (remember_empty and _just_asked((ticker, currency), end)):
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
            if remember_empty and not kept and low <= settled:
                EMPTY_ANSWERS[ticker, currency] = today
            covers = _covered(low, high, kept, settled)
            if remember_empty and high > settled and (covers is None or covers[1] < high):
                RECENT_ANSWERS[ticker, currency] = (high, time.monotonic())
            store.save(ticker, currency, kept, covers)


def _just_asked(key: Key, end: date) -> bool:
    """O provedor respondeu há pouco e ainda não tinha publicado até `end`."""
    asked = RECENT_ANSWERS.get(key)
    return asked is not None and end <= asked[0] and time.monotonic() - asked[1] < RETRY_SECONDS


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
    closes = closes_for(
        store,
        provider,
        {ticker: (currency, None)},
        [last_closed],
        today,
        remember_empty=False,
    )
    covered = store.coverages([(ticker, currency)]).get((ticker, currency))
    if covered is None or covered[1] < min(last_closed, today - timedelta(days=SETTLE_DAYS)):
        return None
    eligible = {d: c for d, c in closes.get(ticker, {}).items() if d <= last_closed}
    if not eligible:
        return None
    best = max(eligible)
    return best, eligible[best]
