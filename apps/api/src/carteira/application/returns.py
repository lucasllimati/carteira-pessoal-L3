"""Rentabilidade da carteira contra CDI, Selic, IPCA e índices da bolsa (ADR 0015).

Parte da série de valor (`value_history`, recalculada do ledger) e dos fluxos do
ledger; os índices vêm dos caches e provedores de sempre:

- CDI: `index_rates` (ADR 0005), completado pelo provedor quando ligado;
- IPCA: provedor mensal (cache em memória), quando ligado;
- Ibovespa: `price_history` (`^BVSP`), só com o opt-in de cotações.

- Dólar (`BRL=X`), S&P 500 (`^GSPC`) e IFIX (`^IFIX`, da B3): mesmo cache e opt-in do Ibovespa;
- Selic: como o CDI, com a série diária do Banco Central.

Em dólar, só o S&P 500 compara; os demais valem para o real.

- Carteira inteira em reais (`combined`, ADR 0019): a série em reais mais a em dólar
  convertida pela PTAX de venda de cada dia (série 1 do SGS, a mesma porta da ADR 0016),
  pedida numa janela fixa antes de montar as séries e só se houver lançamento em dólar.
"""

import uuid
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from typing import Protocol

from carteira.adapters.persistence.repositories import IndexRateRepository
from carteira.application import benchmark
from carteira.application import value_history as value_history_cases
from carteira.application.allocation import load_classes, resolve_keys
from carteira.application.compared_assets import load_compared
from carteira.application.price_history import closes_for
from carteira.application.public_history import PublicHistoryProvider
from carteira.domain.benchmark import RateProvider, SelicProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.holdings import HoldingMark
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.market import UsdRateProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.portfolio.custom_classes import ClassKey
from carteira.domain.portfolio.returns import (
    Flows,
    ReturnPoint,
    cash_flows,
    close_index,
    converted_closes,
    in_reais,
    max_drawdown,
    monthly_gains,
    monthly_index,
    monthly_returns,
    period_pct,
    rate_index,
    time_weighted,
    with_holdings,
    yearly_gains,
    yearly_returns,
)
from carteira.domain.portfolio.value_history import ValuePoint

IBOVESPA = "^BVSP"
IFIX = "^IFIX"  # fundos imobiliários, pela B3 (ADR 0037)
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
    selic: SelicProvider | None = None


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
    selic: Decimal | None = None
    ifix: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Gain:
    """Ganho em dinheiro (valorização, vendas e proventos) e a parte dos proventos."""

    gain: Decimal
    income: Decimal


_NO_GAIN = Gain(Decimal(0), Decimal(0))


@dataclass(frozen=True, slots=True)
class ReturnsMonth:
    month: YearMonth
    portfolio: Decimal
    cdi: Decimal | None
    gain: Gain = _NO_GAIN


@dataclass(frozen=True, slots=True)
class ReturnsYear:
    year: int
    portfolio: Decimal
    cdi: Decimal | None
    gain: Gain = _NO_GAIN
    ipca: Decimal | None = None
    ibovespa: Decimal | None = None
    dollar: Decimal | None = None
    sp500: Decimal | None = None
    selic: Decimal | None = None
    ifix: Decimal | None = None


@dataclass(frozen=True, slots=True)
class ComparedAsset:
    """Um ativo escolhido, nos mesmos dias dos pontos; sem dado, tudo `None` e sem anos."""

    code: str
    values: list[Decimal | None]
    total: Decimal | None
    years: dict[int, Decimal]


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
    # Ganho em dinheiro no período pedido (`since` em diante, ou tudo).
    period_gain: Gain | None = None
    # A série soma a renda fixa e os outros investimentos acompanhados pelo valor.
    with_holdings: bool = False
    # Os ativos escolhidos para comparar, na ordem pedida.
    assets: tuple[ComparedAsset, ...] = ()


def _window_start(today: date) -> date:
    """Começo fixo das buscas dos índices: o mesmo limite da série de valor, nada do
    histórico da pessoa (o Banco Central não vê quando cada um começou a investir)."""
    return YearMonth.from_date(today).shift(-value_history_cases.MAX_SERIES_MONTHS).first_day()


def cdi_and_ipca(
    rates: IndexRateRepository,
    cdi: RateProvider | None,
    ipca: InflationProvider | None,
    currency: Currency,
    today: date,
) -> tuple[dict[date, Decimal], dict[YearMonth, Decimal]]:
    """O CDI e o IPCA da janela fixa, para comparar valores em reais."""
    if currency is not Currency.BRL:
        return {}, {}
    start = _window_start(today)
    with ThreadPoolExecutor(max_workers=1) as aside:
        monthly = aside.submit(_monthly_ipca, ipca, start, today)
        return benchmark.cdi_rates(rates, cdi, start, today, today), monthly.result()


def _monthly_ipca(
    ipca: InflationProvider | None, start: date, today: date
) -> dict[YearMonth, Decimal]:
    return {} if ipca is None else ipca.monthly_ipca(start, today)


def _usd_sell(ptax: UsdRateProvider | None, start: date, today: date) -> dict[date, Decimal]:
    return {} if ptax is None else dict(ptax.usd_sell(start, today))


@dataclass(frozen=True, slots=True)
class _Rates:
    cdi: dict[date, Decimal]
    selic: dict[date, Decimal]
    ipca: dict[YearMonth, Decimal]
    ptax: dict[date, Decimal]


def _benchmark_rates(
    benchmarks: Benchmarks, currency: Currency, today: date, *, dollars: bool
) -> _Rates:
    """CDI, Selic, IPCA e, com `dollars`, a PTAX, pedidos antes de montar a série (que grava
    no cache de preços): a janela é fixa e só depende de hoje, então o Banco Central não vê
    quando a pessoa começou a investir. IPCA e PTAX não usam o banco de dados e vão ao mesmo
    tempo; CDI e Selic gravam o que falta, um de cada vez, na sessão de quem pediu."""
    if currency is not Currency.BRL:
        return _Rates({}, {}, {}, {})
    start = _window_start(today)
    with ThreadPoolExecutor(max_workers=2) as aside:
        ipca = aside.submit(_monthly_ipca, benchmarks.ipca, start, today)
        ptax = aside.submit(_usd_sell, benchmarks.ptax if dollars else None, start, today)
        cdi = benchmark.cdi_rates(benchmarks.rates, benchmarks.cdi, start, today, today)
        selic = benchmark.selic_rates(benchmarks.rates, benchmarks.selic, start, today, today)
        return _Rates(cdi, selic, ipca.result(), ptax.result())


def _index_years(days: list[date], values: list[Decimal | None]) -> dict[int, Decimal]:
    """% do índice em cada ano, nos dias da carteira. Índice que começa depois dela não
    compara: o primeiro ano dele seria menor que o da carteira."""
    if not values or values[0] is None:
        return {}
    points = [
        ReturnPoint(d, v, Decimal(0)) for d, v in zip(days, values, strict=True) if v is not None
    ]
    return {y.year: y.pct for y in yearly_returns(points)}


def _months_and_years(
    whole: list[ReturnPoint],
    rates: dict[date, Decimal],
    series: tuple[list[ValuePoint], dict[date, Flows]],
    indexes: Mapping[str, list[Decimal | None]],
) -> tuple[list[ReturnsMonth], list[ReturnsYear]]:
    """Meses e anos do histórico inteiro, com o CDI do mesmo período (quando cobre) e o
    ganho em dinheiro; nos anos, também os outros índices (`indexes`, nos mesmos dias)."""
    days = [p.day for p in whole]
    cdi = rate_index(days, rates) if rates else [None] * len(days)
    cdi_points = (
        [ReturnPoint(d, v, Decimal(0)) for d, v in zip(days, cdi, strict=True) if v is not None]
        if cdi and cdi[0] is not None
        else []
    )
    cdi_months = {m.month: m.pct for m in monthly_returns(cdi_points)}
    cdi_years = {y.year: y.pct for y in yearly_returns(cdi_points)}
    gain_months = {g.month: Gain(g.gain, g.income) for g in monthly_gains(*series)}
    gain_years = {g.year: Gain(g.gain, g.income) for g in yearly_gains(*series)}
    by_year = {key: _index_years(days, values) for key, values in indexes.items()}
    return (
        [
            ReturnsMonth(
                m.month, m.pct, cdi_months.get(m.month), gain_months.get(m.month, _NO_GAIN)
            )
            for m in monthly_returns(whole)
        ],
        [
            ReturnsYear(
                y.year,
                y.pct,
                cdi_years.get(y.year),
                gain_years.get(y.year, _NO_GAIN),
                **{key: years.get(y.year) for key, years in by_year.items()},
            )
            for y in yearly_returns(whole)
        ],
    )


def _period_gain(points: list[ValuePoint], flows: dict[date, Flows]) -> Gain:
    years = yearly_gains(points, flows)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return Gain(
            sum((y.gain for y in years), Decimal(0)), sum((y.income for y in years), Decimal(0))
        )


def _market_closes(
    sources: value_history_cases.Sources, currency: Currency, days: Sequence[date], today: date
) -> dict[str, dict[date, Decimal]]:
    """Fechamentos dos índices na moeda da série: Ibovespa, IFIX e dólar só em reais,
    S&P 500 nas duas (em reais, convertido pelo dólar do dia).

    Sem cotações ligadas, nada é pedido. Os símbolos são fixos: nada da pessoa sai."""
    if sources.history is None:
        return {}
    in_reais = currency is Currency.BRL
    wanted: dict[str, tuple[Currency, date | None]] = {SP500: (Currency.USD, None)}
    if in_reais:
        wanted |= dict.fromkeys((IBOVESPA, IFIX, DOLLAR), (Currency.BRL, None))
    closes = closes_for(sources.prices, sources.history, wanted, days, today)
    sp500 = closes.get(SP500, {})
    if not in_reais:
        return {"sp500": sp500}
    rates = closes.get(DOLLAR, {})
    return {
        "ibovespa": closes.get(IBOVESPA, {}),
        "ifix": closes.get(IFIX, {}),
        "dollar": rates,
        "sp500": converted_closes(sp500, rates),
    }


def _compared(
    sources: value_history_cases.Sources,
    chosen: tuple[PublicHistoryProvider, Sequence[str]] | None,
    currency: Currency,
    days: tuple[list[date], list[date]],
    today: date,
) -> tuple[ComparedAsset, ...]:
    """`days`: os do período pedido e os do histórico inteiro (para a tabela de anos)."""
    if chosen is None or sources.history is None:
        return ()
    period, every_day = days
    public, codes = chosen
    found = load_compared(
        sources.prices,
        sources.history,
        public,
        codes,
        currency=currency,
        days=every_day,
        today=today,
    )
    result = []
    for code in codes:
        closes = found.get(code, {})
        values = close_index(period, closes)
        years = _index_years(every_day, close_index(every_day, closes))
        result.append(ComparedAsset(code, values, period_pct(values), years))
    return tuple(result)


_MARKETS = ("ibovespa", "dollar", "sp500", "ifix")


def _market_indexes(
    closes: Mapping[str, Mapping[date, Decimal]], days: Sequence[date]
) -> dict[str, list[Decimal | None]]:
    return {key: close_index(days, closes.get(key, {})) for key in _MARKETS}


def _in_dollars(entries: list[LedgerEntry]) -> bool:
    return any(
        (isinstance(e, Trade) and e.unit_price.currency is Currency.USD)
        or (isinstance(e, CorporateEvent) and e.currency is Currency.USD)
        for e in entries
    )


def _of_class(
    sources: value_history_cases.Sources,
    user_id: uuid.UUID,
    entries: list[LedgerEntry],
    currency: Currency,
    asset_class: ClassKey | None,
) -> set[str]:
    """Os códigos da classe na moeda; sem classe, todos."""
    tickers = {entry.ticker for entry in entries}
    if asset_class is None:
        return tickers
    classes = resolve_keys(
        ((ticker, currency) for ticker in tickers), load_classes(sources.assets, user_id)
    )
    return {ticker for ticker in tickers if classes[ticker] == asset_class}


def _series(
    sources: value_history_cases.Sources,
    ptax: Mapping[date, Decimal],
    user_id: uuid.UUID,
    entries: list[LedgerEntry],
    *,
    currency: Currency,
    today: date,
    combined: bool,
    ticker: str | None = None,
    asset_class: ClassKey | None = None,
) -> tuple[list[ValuePoint], dict[date, Flows]] | None:
    """Pontos e fluxos na moeda; com `combined`, a carteira inteira em reais (`None` sem
    PTAX para algum dia com dólar)."""

    def one(money: Currency) -> tuple[list[ValuePoint], dict[date, Flows]]:
        points = value_history_cases.load_value_history(
            sources,
            user_id,
            currency=money,
            asset_class=asset_class,
            today=today,
            max_stale_days=None,
            ticker=ticker,
        )
        wanted = _of_class(sources, user_id, entries, money, asset_class)
        return points, cash_flows(
            entries, money, include=lambda code: ticker in (None, code) and code in wanted
        )

    if not combined:
        return one(currency)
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
    holdings: Sequence[Sequence[HoldingMark]] | None = None,
    ticker: str | None = None,
    asset_class: ClassKey | None = None,
    compared: tuple[PublicHistoryProvider, Sequence[str]] | None = None,
) -> Returns:
    """`ticker`: só aquele ativo (a tela do ativo), sem `combined` nem `holdings`.
    `asset_class`: só os ativos daquela classe (FIIs contra o IFIX), sem `holdings`.

    `since`: o período recomeça em 100 no primeiro ponto a partir dessa data (pontos,
    totais e queda); a tabela de meses fica com o histórico inteiro. `combined` (só em
    reais): a carteira inteira, com o dólar pela PTAX de cada dia (ADR 0019). `holdings`:
    marcos dos investimentos acompanhados pelo valor, na moeda da série, somados à bolsa.
    `compared`: os ativos que a pessoa escolheu para pôr ao lado, e de onde vêm os
    proventos e desdobramentos deles."""
    entries = sources.ledger.list_ledger(user_id)
    if combined and currency is Currency.BRL:
        abroad = _of_class(sources, user_id, entries, Currency.USD, asset_class)
        combined = _in_dollars([entry for entry in entries if entry.ticker in abroad])
    else:
        combined = False
    known = _benchmark_rates(benchmarks, currency, today, dollars=combined)
    rates, selic_daily, monthly = known.cdi, known.selic, known.ipca
    series = _series(
        sources,
        known.ptax,
        user_id,
        entries,
        currency=currency,
        today=today,
        combined=combined,
        ticker=ticker,
        asset_class=asset_class,
    )
    if series is None:
        return Returns([], [], [], Decimal(0), {}, fx_missing=True, combined=True)
    points, flows = series
    if holdings is not None:
        points, flows = with_holdings(points, flows, holdings)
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
    selic = rate_index(days, selic_daily) if selic_daily else [None] * len(days)
    ipca = monthly_index(days, monthly) if monthly else [None] * len(days)
    every_day = [p.day for p in whole]
    # Uma leitura só, com todos os dias: o período escolhido é parte deles.
    closes = _market_closes(sources, currency, every_day, today)
    markets = _market_indexes(closes, days)
    ibovespa, dollar, sp500, ifix = (markets[key] for key in _MARKETS)
    indexes: dict[str, list[Decimal | None]] = {
        "ipca": monthly_index(every_day, monthly) if monthly else [None] * len(every_day),
        "selic": rate_index(every_day, selic_daily) if selic_daily else [None] * len(every_day),
        **_market_indexes(closes, every_day),
    }
    months, years = _months_and_years(whole, rates, (points, flows), indexes)
    in_period = points if since is None else [p for p in points if p.point_date >= since]
    return Returns(
        points=[
            ReturnsPoint(
                p.day,
                p.index,
                p.drawdown,
                cdi[i],
                ipca[i],
                ibovespa[i],
                dollar[i],
                sp500[i],
                selic=selic[i],
                ifix=ifix[i],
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
            "selic": period_pct(selic),
            "ifix": period_pct(ifix),
        },
        combined=combined,
        period_gain=_period_gain(in_period, flows),
        with_holdings=holdings is not None,
        assets=_compared(sources, compared, currency, (days, every_day), today),
    )
