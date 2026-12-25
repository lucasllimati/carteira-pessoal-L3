"""Comparação com o CDI: o mesmo intervalo de dias, dia útil a dia útil.

- A taxa diária do CDI (série 12 do SGS do Banco Central, % ao dia) de um dia vale
  até o dia útil seguinte. Um saldo é o do fim do dia, então o período de S a E rende
  as taxas dos dias úteis d com S <= d < E.
- Sem taxas cobrindo o período inteiro (com folga para fins de semana e feriados), não
  há comparação: melhor nada do que um número errado. Isso vale também para um buraco
  no meio do período.
- Vários períodos seguidos são encadeados: (1 + a)(1 + b) - 1, no rendimento e no CDI.
- "% do CDI" = rendimento / CDI x 100, só com CDI positivo.
"""

import itertools
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext
from typing import Protocol

from carteira.domain.holdings import ValuationPeriod
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_HUNDRED = Decimal(100)
# Folga para fins de semana e feriados emendados (Carnaval: sábado a quarta).
_START_SLACK = timedelta(days=4)
_END_SLACK = timedelta(days=5)
# Entre dois dias úteis seguidos há no máximo 5 dias (Carnaval); mais que isso é falta.
_MAX_GAP = timedelta(days=6)


class RateProvider(Protocol):
    """Taxas diárias do CDI (% ao dia) por data; vazio quando não deu para buscar."""

    def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]: ...


class SelicProvider(Protocol):
    """Taxas diárias da Selic (% ao dia) por data; vazio quando não deu para buscar."""

    def daily_selic(self, start: date, end: date) -> dict[date, Decimal]: ...


@dataclass(frozen=True, slots=True)
class Comparison:
    start: date
    end: date
    yield_pct: Decimal
    benchmark_pct: Decimal

    @property
    def pct_of_benchmark(self) -> Decimal | None:
        if self.benchmark_pct <= 0:
            return None
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.yield_pct / self.benchmark_pct * _HUNDRED


def holes(days: Iterable[date]) -> list[tuple[date, date]]:
    """Trechos (primeiro e último dia) em que faltam taxas entre dois dias conhecidos."""
    known = sorted(days)
    one = timedelta(days=1)
    return [(a + one, b - one) for a, b in itertools.pairwise(known) if b - a > _MAX_GAP]


def compound_pct(rates: Mapping[date, Decimal], start: date, end: date) -> Decimal | None:
    """CDI acumulado (%) dos dias úteis de `start` (inclusive) a `end` (exclusive)."""
    if not rates or end <= start:
        return None
    if min(rates) > start + _START_SLACK or max(rates) < end - _END_SLACK:
        return None
    if any(low < end and high >= start for low, high in holes(rates)):
        return None
    factor = Decimal(1)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day in sorted(d for d in rates if start <= d < end):
            factor *= 1 + rates[day] / _HUNDRED
        return (factor - 1) * _HUNDRED


def compare_periods(
    periods: Sequence[ValuationPeriod],
    rates: Mapping[date, Decimal],
    since: date | None = None,
) -> Comparison | None:
    """Rendimento encadeado dos períodos contra o CDI dos mesmos dias.

    Entram os períodos com % (base positiva), com CDI conhecido e que terminam depois
    de `since` (quando dado).
    """
    yield_factor = bench_factor = Decimal(1)
    first: date | None = None
    last: date | None = None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for period in periods:
            if since is not None and period.end <= since:
                continue
            pct = period.pct
            bench = compound_pct(rates, period.start, period.end)
            if pct is None or bench is None:
                continue
            yield_factor *= 1 + pct / _HUNDRED
            bench_factor *= 1 + bench / _HUNDRED
            first = period.start if first is None else first
            last = period.end
        if first is None or last is None:
            return None
        return Comparison(
            start=first,
            end=last,
            yield_pct=(yield_factor - 1) * _HUNDRED,
            benchmark_pct=(bench_factor - 1) * _HUNDRED,
        )
