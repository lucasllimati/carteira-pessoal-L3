"""Rentabilidade da carteira contra CDI, IPCA e Ibovespa (ADR 0015).

Parte da série de valor (`value_history`, recalculada do ledger) e dos fluxos do
ledger; os índices vêm dos caches e provedores de sempre:

- CDI: `index_rates` (ADR 0005), completado pelo provedor quando ligado;
- IPCA: provedor mensal (cache em memória), quando ligado;
- Ibovespa: `price_history` (`^BVSP`), só com o opt-in de cotações.

- Dólar (`BRL=X`) e S&P 500 (`^GSPC`): mesmo cache e opt-in do Ibovespa.

Em dólar, só o S&P 500 compara; os demais valem para o real.

- Carteira inteira em reais (`combined`, ADR 0019): a série em reais mais a em dólar
  convertida pela PTAX de venda de cada dia (série 1 do SGS, a mesma porta da ADR 0016),
  pedida numa janela fixa antes de montar as séries e só se houver lançamento em dólar.
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from carteira.adapters.persistence.repositories import IndexRateRepository
from carteira.application import benchmark
from carteira.application import value_history as value_history_cases
from carteira.application.price_history import closes_for
from carteira.domain.benchmark import RateProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.market import UsdRateProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.returns import (
    Flows,
    ReturnPoint,
    cash_flows,
    close_index,
    converted_closes,
    in_reais,
    max_drawdown,
    monthly_index,
    monthly_returns,
    period_pct,
    rate_index,
    time_weighted,
    yearly_returns,
)
from carteira.domain.portfolio.value_history import ValuePoint

IBOVESPA = "^BVSP"
DOLLAR = "BRL=X"  # reais por dólar
SP500 = "^GSPC"


class InflationProvider(Protocol):
    def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]: ...


@dataclass(frozen=True, slots=True)
class Benchmarks:
    rates: IndexRateRepository
    cdi: RateProvider | None
    ipca: InflationProvider | None
    ptax: UsdRateProvider | None = None


@dataclass(frozen=True, slots=True)
class ReturnsPoint:
    day: date
    portfolio: Decimal
    drawdown: Decimal
    cdi: Decimal | None
    ipca: Decimal | None
    ibovespa: Decimal | None
    dollar: Decimal | None
    sp500: Decimal | None


@dataclass(frozen=True, slots=True)
class ReturnsMonth:
    month: YearMonth
    portfolio: Decimal
    cdi: Decimal | None


@dataclass(frozen=True, slots=True)
class ReturnsYear:
    year: int
    portfolio: Decimal
    cdi: Decimal | None


@dataclass(frozen=True, slots=True)
class Returns:
    points: list[ReturnsPoint]
    months: list[ReturnsMonth]
    years: list[ReturnsYear]
    max_drawdown: Decimal
    totals: dict[str, Decimal | None]
    # Carteira inteira em reais sem PTAX para algum dia com dólar: nada sai (ADR 0019).
    fx_missing: bool = False
    # A soma das moedas de fato ocorreu (pedida, em reais e com lançamento em dólar).
    combined: bool = False


def _window_start(today: date) -> date:
    """Começo fixo das buscas dos índices: o mesmo limite da série de valor, nada do
    histórico da pessoa (o Banco Central não vê quando cada um começou a investir)."""
    return YearMonth.from_date(today).shift(-value_history_cases.MAX_SERIES_MONTHS).first_day()


def _benchmark_rates(
    benchmarks: Benchmarks, currency: Currency, today: date
) -> tuple[dict[date, Decimal], dict[YearMonth, Decimal]]:
    """CDI e IPCA pedidos antes de montar a série (que grava no cache de preços): a
    janela é fixa e só depende de hoje."""
    if currency is not Currency.BRL:
        return {}, {}
    start = _window_start(today)
    ipca = benchmarks.ipca.monthly_ipca(start, today) if benchmarks.ipca is not None else {}
    cdi = benchmark.cdi_rates(benchmarks.rates, benchmarks.cdi, start, today, today)
    return cdi, ipca


def _months_and_years(
    whole: list[ReturnPoint], rates: dict[date, Decimal]
) -> tuple[list[ReturnsMonth], list[ReturnsYear]]:
    """Meses e anos do histórico inteiro, com o CDI do mesmo período (quando cobre)."""
    days = [p.day for p in whole]
    cdi = rate_index(days, rates) if rates else [None] * len(days)
    cdi_points = (
        [ReturnPoint(d, v, Decimal(0)) for d, v in zip(days, cdi, strict=True) if v is not None]
        if cdi and cdi[0] is not None
        else []
    )
    cdi_months = {m.month: m.pct for m in monthly_returns(cdi_points)}
    cdi_years = {y.year: y.pct for y in yearly_returns(cdi_points)}
    return (
        [ReturnsMonth(m.month, m.pct, cdi_months.get(m.month)) for m in monthly_returns(whole)],
        [ReturnsYear(y.year, y.pct, cdi_years.get(y.year)) for y in yearly_returns(whole)],
    )


def _market_indexes(
    sources: value_history_cases.Sources, currency: Currency, days: list[date], today: date
) -> dict[str, list[Decimal | None]]:
    """Ibovespa, dólar e S&P 500 em base 100, na moeda da carteira (em dólar, só o S&P).
    Sem cotações ligadas, nada é pedido. Os símbolos são fixos: nada da pessoa sai."""
    empty: list[Decimal | None] = [None] * len(days)
    result = {"ibovespa": empty, "dollar": empty, "sp500": empty}
    if sources.history is None:
        return result
    in_reais = currency is Currency.BRL
    wanted: dict[str, tuple[Currency, date | None]] = {SP500: (Currency.USD, None)}
    if in_reais:
        wanted |= {IBOVESPA: (Currency.BRL, None), DOLLAR: (Currency.BRL, None)}
    closes = closes_for(sources.prices, sources.history, wanted, days, today)
    sp500 = closes.get(SP500, {})
    if in_reais:
        rates = closes.get(DOLLAR, {})
        sp500 = converted_closes(sp500, rates)
        result["ibovespa"] = close_index(days, closes.get(IBOVESPA, {}))
        result["dollar"] = close_index(days, rates)
    result["sp500"] = close_index(days, sp500)
    return result


def _in_dollars(entries: list[LedgerEntry]) -> bool:
    return any(
        (isinstance(e, Trade) and e.unit_price.currency is Currency.USD)
        or (isinstance(e, CorporateEvent) and e.currency is Currency.USD)
        for e in entries
    )


def _series(
    sources: value_history_cases.Sources,
    benchmarks: Benchmarks,
    user_id: uuid.UUID,
    entries: list[LedgerEntry],
    *,
    currency: Currency,
    today: date,
    combined: bool,
) -> tuple[list[ValuePoint], dict[date, Flows]] | None:
    """Pontos e fluxos na moeda; com `combined`, a carteira inteira em reais (`None` sem
    PTAX para algum dia com dólar)."""

    def one(money: Currency) -> tuple[list[ValuePoint], dict[date, Flows]]:
        points = value_history_cases.load_value_history(
            sources, user_id, currency=money, asset_class=None, today=today, max_stale_days=None
        )
        return points, cash_flows(entries, money, include=lambda _: True)

    if not combined:
        return one(currency)
    # Antes das séries (que gravam no cache de preços), numa janela fixa: o Banco Central
    # não vê quando a pessoa começou a investir no exterior.
    ptax = (
        dict(benchmarks.ptax.usd_sell(_window_start(today), today))
        if benchmarks.ptax is not None
        else {}
    )
    (brl_points, brl_flows), (usd_points, usd_flows) = one(Currency.BRL), one(Currency.USD)
    return in_reais(brl_points, usd_points, brl_flows, usd_flows, ptax)


def load_returns(
    sources: value_history_cases.Sources,
    benchmarks: Benchmarks,
    user_id: uuid.UUID,
    *,
    currency: Currency,
    today: date,
    since: date | None = None,
    combined: bool = False,
) -> Returns:
    """`since`: o período recomeça em 100 no primeiro ponto a partir dessa data (pontos,
    totais e queda); a tabela de meses fica com o histórico inteiro. `combined` (só em
    reais): a carteira inteira, com o dólar pela PTAX de cada dia (ADR 0019)."""
    rates, monthly = _benchmark_rates(benchmarks, currency, today)
    entries = sources.ledger.list_ledger(user_id)
    combined = combined and currency is Currency.BRL and _in_dollars(entries)
    series = _series(
        sources, benchmarks, user_id, entries, currency=currency, today=today, combined=combined
    )
    if series is None:
        return Returns([], [], [], Decimal(0), {}, fx_missing=True, combined=True)
    points, flows = series
    whole = time_weighted(points, flows)
    portfolio = (
        whole
        if since is None
        else time_weighted([p for p in points if p.point_date >= since], flows)
    )
    if not portfolio:
        return Returns([], [], [], Decimal(0), {})
    days = [p.day for p in portfolio]
    cdi = rate_index(days, rates) if rates else [None] * len(days)
    ipca = monthly_index(days, monthly) if monthly else [None] * len(days)
    markets = _market_indexes(sources, currency, days, today)
    ibovespa, dollar, sp500 = (markets[key] for key in ("ibovespa", "dollar", "sp500"))
    months, years = _months_and_years(whole, rates)
    return Returns(
        points=[
            ReturnsPoint(
                p.day, p.index, p.drawdown, cdi[i], ipca[i], ibovespa[i], dollar[i], sp500[i]
            )
            for i, p in enumerate(portfolio)
        ],
        months=months,
        years=years,
        max_drawdown=max_drawdown(portfolio),
        totals={
            "portfolio": period_pct([p.index for p in portfolio]),
            "cdi": period_pct(cdi),
            "ipca": period_pct(ipca),
            "ibovespa": period_pct(ibovespa),
            "dollar": period_pct(dollar),
            "sp500": period_pct(sp500),
        },
        combined=combined,
    )
