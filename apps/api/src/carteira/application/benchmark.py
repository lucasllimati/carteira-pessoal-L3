"""Rendimento comparado ao CDI (renda fixa e reserva em reais).

- As taxas diárias ficam em `index_rates` (referência global). Só o que falta é
  pedido ao provedor, e só dias já publicados (antes de hoje) são guardados.
- Sem provedor (`BENCHMARKS_ENABLED=false`) ou com falha na busca, vale o que já está
  guardado; sem cobertura, não há comparação (nunca erro).
- Por investimento: o último período entre saldos e os últimos 12 meses (períodos
  que terminam nos últimos 365 dias, encadeados). Na reserva: a média do "% do CDI"
  de 12 meses de cada investimento, ponderada pelo valor atual.
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.adapters.persistence.repositories import IndexRateRepository
from carteira.application.holdings import HoldingView
from carteira.domain.benchmark import (
    Comparison,
    RateProvider,
    SelicProvider,
    compare_periods,
    holes,
)
from carteira.domain.holdings import valuation_periods
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency

CDI = "cdi"
SELIC = "selic"
YEAR = timedelta(days=365)
# Folga até o primeiro dia útil guardado / depois do último (fim de semana + feriado).
_HEAD_SLACK = timedelta(days=4)

type Rates = dict[date, Decimal]
type RatesFor = Callable[[date, date], Rates]


@dataclass(frozen=True, slots=True)
class HoldingVsCdi:
    holding_id: object
    last: Comparison | None
    twelve_months: Comparison | None


@dataclass(frozen=True, slots=True)
class ReserveVsCdi:
    pct_of_cdi: Decimal | None  # média ponderada pelo valor atual
    holdings: tuple[HoldingVsCdi, ...]


def cdi_rates(
    repo: IndexRateRepository,
    provider: RateProvider | None,
    start: date,
    end: date,
    today: date,
) -> Rates:
    """CDI de `start` a `end` (só dias antes de hoje), completando o cache."""
    fetch = None if provider is None else provider.daily_cdi
    return _daily_rates(repo, CDI, fetch, (start, end), today)


def selic_rates(
    repo: IndexRateRepository,
    provider: SelicProvider | None,
    start: date,
    end: date,
    today: date,
) -> Rates:
    """O mesmo com a Selic diária (projeção de "Selic + taxa", ADR 0020)."""
    fetch = None if provider is None else provider.daily_selic
    return _daily_rates(repo, SELIC, fetch, (start, end), today)


def _daily_rates(
    repo: IndexRateRepository,
    series: str,
    fetch: RatesFor | None,
    period: tuple[date, date],
    today: date,
) -> Rates:
    start, end = period
    end = min(end, today - timedelta(days=1))
    if start > end:
        return {}
    stored = repo.rates(series, start, end)
    if fetch is None:
        return stored
    for low, high in _missing(stored, start, end):
        fetched = {d: r for d, r in fetch(low, high).items() if low <= d <= high}
        repo.save(series, fetched)
        stored.update(fetched)
    return stored


def _missing(stored: Rates, start: date, end: date) -> list[tuple[date, date]]:
    if not stored:
        return [(start, end)]
    ranges: list[tuple[date, date]] = []
    first, last = min(stored), max(stored)
    if first > start + _HEAD_SLACK:
        ranges.append((start, first - timedelta(days=1)))
    # Dois pedidos distantes deixam um buraco no meio do cache.
    ranges.extend(holes(stored))
    if last < end:
        ranges.append((last + timedelta(days=1), end))
    return ranges


def holding_vs_cdi(view: HoldingView, rates_for: RatesFor, today: date) -> HoldingVsCdi | None:
    if view.currency is not Currency.BRL:
        return None
    periods = valuation_periods((e.entry for e in view.entries), view.currency)
    if not periods:
        return None
    rates = rates_for(periods[0].start, periods[-1].end)
    return HoldingVsCdi(
        holding_id=view.id,
        last=compare_periods(periods[-1:], rates),
        twelve_months=compare_periods(periods, rates, since=today - YEAR),
    )


def reserve_vs_cdi(
    views: Iterable[HoldingView], rates_for: RatesFor, today: date
) -> ReserveVsCdi | None:
    compared: list[tuple[HoldingView, HoldingVsCdi]] = []
    for view in views:
        result = holding_vs_cdi(view, rates_for, today)
        if result is not None:
            compared.append((view, result))
    if not compared:
        return None
    weighted = total = Decimal(0)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for view, result in compared:
            year = result.twelve_months
            share = None if year is None else year.pct_of_benchmark
            value = view.summary.current_value.amount
            if share is None or value <= 0:
                continue
            weighted += share * value
            total += value
        average = weighted / total if total > 0 else None
    return ReserveVsCdi(pct_of_cdi=average, holdings=tuple(result for _, result in compared))
