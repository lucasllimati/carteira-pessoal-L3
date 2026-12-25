"""Marcação na curva e valor pelo Tesouro dos investimentos por valor (ADR 0020).

- Projeção bruta, só para investimentos em reais com indexador:
  o valor na curva hoje e no vencimento (quando informado e ainda por vir).
- Premissas, devolvidas junto para a tela mostrar:
  - CDI: média das taxas diárias guardadas dos últimos 30 dias (`index_rates`, ADR
    0005), anualizada em 252 dias úteis. Nos dias passados, vale o CDI publicado.
  - Selic: a mesma conta com a taxa diária da Selic (série própria no mesmo cache).
  - IPCA: acumulado dos 12 últimos meses publicados (provedor do Banco Central, cache
    em memória, ADR 0015). Sem os 12 meses, não há projeção de IPCA.
- Só busca CDI, Selic ou IPCA se algum investimento usa aquele indexador. `market_premises`
  busca CDI e IPCA, para o simulador (`GET /market/premises`).
- Líquido estimado (caso rf-001): com a tributação do investimento (no Tesouro, sempre a
  tabela regressiva), o IOF e o IR que seriam retidos num resgate total naquela data,
  cada aplicação pelo seu prazo (`cost_lots`). Sem tributação informada, sem líquido.
- Tesouro: com o opt-in de cotações, o valor de hoje do título ligado = PU de resgate
  do arquivo público x quantidade. Sem o preço daquele título, fica sem valor.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from carteira.application.holdings import HoldingView, tax_regime_of
from carteira.domain.calendar import YearMonth
from carteira.domain.fixed_income import (
    DAILY_KINDS,
    Assumptions,
    IndexKind,
    TreasuryKey,
    TreasuryPrice,
    accumulated_pct,
    annualized_daily_pct,
    effective_annual_pct,
    project,
    treasury_value,
)
from carteira.domain.holdings import cost_lots, curve_basis
from carteira.domain.money import Currency, Money
from carteira.domain.tax.fixed_income import NetEstimate, net_estimate
from carteira.domain.tax.rules import NoRuleInForceError

DAILY_WINDOW = timedelta(days=30)
IPCA_MONTHS = 12
_IPCA_LOOKBACK = timedelta(days=430)

type RatesFor = Callable[[date, date], dict[date, Decimal]]


class InflationProvider(Protocol):
    def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]: ...


@dataclass(frozen=True, slots=True)
class Premises:
    """Premissas usadas, para a tela; `None` = sem dado."""

    cdi_annual_pct: Decimal | None
    cdi_days: int  # dias com CDI publicado na média
    ipca_12m_pct: Decimal | None
    ipca_until: YearMonth | None  # último mês do IPCA usado
    published_cdi: Mapping[date, Decimal]
    selic_annual_pct: Decimal | None = None
    selic_days: int = 0
    published_selic: Mapping[date, Decimal] = field(default_factory=dict)

    @property
    def assumptions(self) -> Assumptions:
        return Assumptions(
            cdi_annual_pct=self.cdi_annual_pct,
            ipca_annual_pct=self.ipca_12m_pct,
            selic_annual_pct=self.selic_annual_pct,
        )

    def published_for(self, kind: IndexKind) -> Mapping[date, Decimal]:
        return self.published_selic if kind is IndexKind.SELIC else self.published_cdi


@dataclass(frozen=True, slots=True)
class Projection:
    value_today: Money | None  # na curva, hoje
    at_maturity: Money | None  # no vencimento (só se ainda por vir)
    annual_pct: Decimal | None  # taxa anual equivalente pela premissa
    net_today: NetEstimate | None = None  # líquido estimado (IOF e IR), caso rf-001
    net_at_maturity: NetEstimate | None = None


NO_PREMISES = Premises(None, 0, None, None, {})


def premises(
    views: Iterable[HoldingView],
    rates_for: RatesFor,
    ipca: InflationProvider | None,
    today: date,
    selic_for: RatesFor,
) -> Premises:
    """Busca só o que os indexadores em uso pedem."""
    # Cada indexador em uso, com o dia do fluxo mais antigo (só importa nas séries diárias).
    kinds: dict[IndexKind, date] = {}
    for view in views:
        if view.indexer is None or view.currency is not Currency.BRL:
            continue
        kind = view.indexer.kind
        earliest = kinds.setdefault(kind, today - DAILY_WINDOW)
        if kind in DAILY_KINDS:
            flows = curve_basis((e.entry for e in view.entries), view.currency)
            if flows:
                kinds[kind] = min(earliest, flows[0][0])
    found = _premises_for(kinds, rates_for, ipca, today)
    if IndexKind.SELIC not in kinds:
        return found
    published, annual, days = _daily_premise(selic_for, kinds[IndexKind.SELIC], today)
    return replace(found, selic_annual_pct=annual, selic_days=days, published_selic=published)


def market_premises(rates_for: RatesFor, ipca: InflationProvider | None, today: date) -> Premises:
    """CDI e IPCA recentes sem depender de investimento cadastrado (ponto de partida do
    simulador). As mesmas contas e janelas da projeção."""
    start = today - DAILY_WINDOW
    return _premises_for({IndexKind.CDI: start, IndexKind.IPCA: start}, rates_for, ipca, today)


def _daily_premise(
    rates_for: RatesFor, earliest: date, today: date
) -> tuple[Mapping[date, Decimal], Decimal | None, int]:
    """Taxas publicadas, a premissa anual (média da janela recente) e os dias da média."""
    published = rates_for(earliest, today)
    recent = [rate for day, rate in published.items() if day >= today - DAILY_WINDOW]
    return published, annualized_daily_pct(recent), len(recent)


def _premises_for(
    kinds: Mapping[IndexKind, date],
    rates_for: RatesFor,
    ipca: InflationProvider | None,
    today: date,
) -> Premises:
    published: Mapping[date, Decimal] = {}
    cdi_annual: Decimal | None = None
    cdi_days = 0
    if IndexKind.CDI in kinds:
        published, cdi_annual, cdi_days = _daily_premise(rates_for, kinds[IndexKind.CDI], today)
    ipca_pct: Decimal | None = None
    ipca_until: YearMonth | None = None
    if IndexKind.IPCA in kinds and ipca is not None:
        monthly = ipca.monthly_ipca(today - _IPCA_LOOKBACK, today)
        last = sorted(monthly)[-IPCA_MONTHS:]
        if len(last) == IPCA_MONTHS and last[0] == last[-1].shift(-(IPCA_MONTHS - 1)):
            ipca_pct = accumulated_pct(monthly[month] for month in last)
            ipca_until = last[-1]
    return Premises(cdi_annual, cdi_days, ipca_pct, ipca_until, published)


def projection(view: HoldingView, found: Premises, today: date) -> Projection | None:
    """Estimativa bruta; `None` sem indexador, fora de reais ou sem valor."""
    if view.indexer is None or view.currency is not Currency.BRL:
        return None
    flows = curve_basis((e.entry for e in view.entries), view.currency)
    if not flows:
        return None
    try:
        return _projection(view, flows, found, today)
    except ArithmeticError:
        return None  # valores absurdos: sem projeção, nunca 500


def _projection(
    view: HoldingView, flows: list[tuple[date, Decimal]], found: Premises, today: date
) -> Projection | None:
    if view.indexer is None:
        return None
    assumptions = found.assumptions
    published = found.published_for(view.indexer.kind)
    value_today = project(flows, today, view.indexer, assumptions, today, published, view.currency)
    at_maturity = None
    if view.maturity_date is not None and view.maturity_date > today:
        at_maturity = project(
            flows,
            view.maturity_date,
            view.indexer,
            assumptions,
            today,
            published,
            view.currency,
        )
    annual = effective_annual_pct(view.indexer, assumptions)
    return Projection(
        value_today=value_today,
        at_maturity=at_maturity,
        annual_pct=annual,
        net_today=_net(view, value_today, today, today),
        net_at_maturity=(
            None
            if at_maturity is None or view.maturity_date is None
            else _net(view, at_maturity, view.maturity_date, today)
        ),
    )


def _net(view: HoldingView, gross: Money | None, on: date, today: date) -> NetEstimate | None:
    """IOF e IR se tudo fosse resgatado em `on`, com o custo aplicado até hoje."""
    regime = tax_regime_of(view)
    if regime is None or gross is None:
        return None
    lots = cost_lots((e.entry for e in view.entries), view.currency, today)
    if not lots:
        return None
    try:
        return net_estimate(gross.amount, lots, regime, on)
    except NoRuleInForceError:
        return None  # ex.: 5% antes de 2027 (cadastro incoerente): sem líquido


@dataclass(frozen=True, slots=True)
class TreasuryQuote:
    value: Money
    price: TreasuryPrice


def treasury_quote(
    view: HoldingView, prices: Mapping[TreasuryKey, TreasuryPrice]
) -> TreasuryQuote | None:
    """Valor de hoje pelo PU de resgate público x quantidade; `None` sem o título."""
    if view.treasury is None or view.maturity_date is None:
        return None
    bond, quantity = view.treasury
    price = prices.get((bond, view.maturity_date))
    if price is None:
        return None
    return TreasuryQuote(value=treasury_value(price, quantity), price=price)
