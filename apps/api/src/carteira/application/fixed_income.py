"""Marcação na curva e valor pelo Tesouro dos investimentos por valor (ADR 0020).

- Projeção bruta, só para investimentos em reais com indexador:
  o valor na curva hoje e no vencimento (quando informado e ainda por vir).
- Premissas, devolvidas junto para a tela mostrar:
  - CDI: média das taxas diárias guardadas dos últimos 30 dias (`index_rates`, ADR
    0005), anualizada em 252 dias úteis. Nos dias passados, vale o CDI publicado.
  - Selic: a mesma conta com a taxa diária da Selic (série própria no mesmo cache).
  - IPCA: acumulado dos 12 últimos meses publicados (provedor do Banco Central, cache
    em memória, ADR 0015). Sem os 12 meses, não há projeção de IPCA. Nos meses passados
    vale o IPCA publicado. A série é pedida sempre desde `IPCA_START`, igual para todos.
- Curva desde a aplicação (`growth`): o valor projetado mês a mês desde o primeiro aporte
  até o vencimento (ou 12 meses adiante), com os saldos informados para comparar.
- Só busca CDI, Selic ou IPCA se algum investimento usa aquele indexador. `market_premises`
  busca CDI e IPCA, para o simulador (`GET /market/premises`).
- Líquido estimado (caso rf-001): com a tributação do investimento (no Tesouro, sempre a
  tabela regressiva), o IOF e o IR que seriam retidos num resgate total naquela data,
  cada aplicação pelo seu prazo (`cost_lots`). Sem tributação informada, sem líquido.
- Tesouro: com o opt-in de cotações, o valor de hoje do título ligado = PU de resgate
  do arquivo público x quantidade. Sem o preço daquele título, fica sem valor.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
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
    ipca_by_day,
    project,
    project_days,
    treasury_value,
)
from carteira.domain.holdings import cost_lots, curve_basis, curve_since_start
from carteira.domain.money import Currency, Money
from carteira.domain.tax.fixed_income import NetEstimate, net_estimate
from carteira.domain.tax.rules import NoRuleInForceError

DAILY_WINDOW = timedelta(days=30)
IPCA_MONTHS = 12
IPCA_START = date(2000, 1, 1)
MAX_CURVE_POINTS = 120  # de cada lado de hoje
_AHEAD_MONTHS = 12  # sem vencimento, quanto a curva anda para a frente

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
    published_ipca: Mapping[date, Decimal] = field(default_factory=dict)  # por dia útil

    @property
    def assumptions(self) -> Assumptions:
        return Assumptions(
            cdi_annual_pct=self.cdi_annual_pct,
            ipca_annual_pct=self.ipca_12m_pct,
            selic_annual_pct=self.selic_annual_pct,
        )

    def published_for(self, kind: IndexKind) -> Mapping[date, Decimal]:
        series = {
            IndexKind.CDI: self.published_cdi,
            IndexKind.SELIC: self.published_selic,
            IndexKind.IPCA: self.published_ipca,
        }
        return series.get(kind, {})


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
    *,
    since_start: bool = False,
) -> Premises:
    """Busca só o que os indexadores em uso pedem; com `since_start`, as taxas diárias vêm
    desde a primeira aplicação (para `growth`), e não só desde o último saldo."""
    # Cada indexador em uso, com o dia do fluxo mais antigo (só importa nas séries diárias).
    kinds: dict[IndexKind, date] = {}
    for view in views:
        if view.indexer is None or view.currency is not Currency.BRL:
            continue
        kind = view.indexer.kind
        earliest = kinds.setdefault(kind, today - DAILY_WINDOW)
        if kind is IndexKind.PREFIXED:
            continue
        flows = _flows(view, since_start=since_start)
        if flows:
            # As séries diárias são pedidas por blocos: o dia da aplicação não sai daqui.
            first = _block_start(flows[0][0]) if kind in DAILY_KINDS else flows[0][0]
            kinds[kind] = min(earliest, first)
    found = _premises_for(kinds, rates_for, ipca, today)
    if IndexKind.SELIC not in kinds:
        return found
    published, annual, days = _daily_premise(selic_for, kinds[IndexKind.SELIC], today)
    return replace(found, selic_annual_pct=annual, selic_days=days, published_selic=published)


def _block_start(day: date) -> date:
    """1º de janeiro do bloco de 5 anos do dia (2020, 2025...), igual para todos."""
    return date(day.year - day.year % 5, 1, 1)


def _flows(view: HoldingView, *, since_start: bool) -> list[tuple[date, Decimal]]:
    entries = [e.entry for e in view.entries]
    if not since_start:
        return curve_basis(entries, view.currency)
    start = curve_since_start(entries, view.currency)
    return [] if start is None else start.flows


def market_premises(
    rates_for: RatesFor,
    ipca: InflationProvider | None,
    today: date,
    selic_for: RatesFor | None = None,
) -> Premises:
    """CDI e IPCA recentes sem depender de investimento cadastrado (ponto de partida do
    simulador e do comparador, que pede também a Selic). As mesmas contas e janelas da
    projeção."""
    start = today - DAILY_WINDOW
    found = _premises_for({IndexKind.CDI: start, IndexKind.IPCA: start}, rates_for, ipca, today)
    if selic_for is None:
        return found
    published, annual, days = _daily_premise(selic_for, start, today)
    return replace(found, selic_annual_pct=annual, selic_days=days, published_selic=published)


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
    ipca_daily: Mapping[date, Decimal] = {}
    if IndexKind.IPCA in kinds and ipca is not None:
        monthly = ipca.monthly_ipca(IPCA_START, today)
        last = sorted(monthly)[-IPCA_MONTHS:]
        if len(last) == IPCA_MONTHS and last[0] == last[-1].shift(-(IPCA_MONTHS - 1)):
            ipca_pct = accumulated_pct(monthly[month] for month in last)
            ipca_until = last[-1]
            first = YearMonth.from_date(kinds[IndexKind.IPCA])
            ipca_daily = ipca_by_day({m: rate for m, rate in monthly.items() if m >= first})
    return Premises(
        cdi_annual, cdi_days, ipca_pct, ipca_until, published, published_ipca=ipca_daily
    )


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


@dataclass(frozen=True, slots=True)
class Real:
    """Um valor real e o da curva no mesmo dia."""

    day: date
    value: Money
    projected: Money | None  # `None` depois do vencimento, quando a taxa já não rende
    from_treasury: bool = False  # preço de resgate do Tesouro, não saldo informado

    @property
    def gap(self) -> Money | None:
        """Real menos projetado."""
        if self.projected is None:
            return None
        return Money(self.value.amount - self.projected.amount, self.value.currency)

    @property
    def gap_pct(self) -> Decimal | None:
        if self.gap is None or self.projected is None or self.projected.amount <= 0:
            return None
        return self.gap.amount / self.projected.amount * 100


@dataclass(frozen=True, slots=True)
class Growth:
    """A curva da taxa combinada desde a aplicação e os valores reais conhecidos."""

    points: list[tuple[date, Money]]  # em ordem; depois de hoje é projeção
    reals: list[Real]
    # Fim de cada mês pelo preço de resgate do Tesouro, desde a última compra ou resgate.
    market: list[Real] = field(default_factory=list)


def growth(
    view: HoldingView, found: Premises, today: date, quote: "TreasuryQuote | None" = None
) -> Growth | None:
    """A curva desde a aplicação; `None` sem indexador, fora de reais ou sem valor."""
    if view.indexer is None or view.currency is not Currency.BRL:
        return None
    start = curve_since_start((e.entry for e in view.entries), view.currency)
    if start is None or start.flows[0][0] > today:
        return None
    first = start.flows[0][0]
    known = [(day, Money(value, view.currency), False) for day, value in start.balances]
    if quote is not None and quote.price.base_date >= max([first, *(day for day, _, _ in known)]):
        known.append((quote.price.base_date, quote.value, True))
    known = known[-MAX_CURVE_POINTS:]
    # A quantidade informada é a de hoje: antes da última compra ou resgate era outra.
    settled = max(day for day, _ in start.flows)
    priced = [] if quote is None else [(d, v) for d, v in quote.history if settled <= d <= today]
    priced = priced[-MAX_CURVE_POINTS:]
    days = _curve_days(first, view.maturity_date, today)
    try:
        values = project_days(
            start.flows,
            {*days, *(day for day, _, _ in known), *(day for day, _ in priced)},
            view.indexer,
            found.assumptions,
            today,
            found.published_for(view.indexer.kind),
        )
    except ArithmeticError:
        return None  # valores absurdos: sem curva, nunca 500
    if not values:
        return None

    def real(day: date, value: Money, *, from_treasury: bool) -> Real:
        projected = Money(values[day], view.currency) if day <= days[-1] else None
        return Real(day, value, projected, from_treasury)

    return Growth(
        points=[(day, Money(values[day], view.currency)) for day in days],
        reals=[real(day, value, from_treasury=treasury) for day, value, treasury in known],
        # Um ponto só não faz linha.
        market=[real(day, value, from_treasury=True) for day, value in priced]
        if len(priced) > 1
        else [],
    )


def _curve_days(first: date, maturity: date | None, today: date) -> list[date]:
    """O começo, os dias 1º, hoje e o fim; prazos longos ficam com menos pontos."""
    end = YearMonth.from_date(today).shift(_AHEAD_MONTHS).first_day()
    if maturity is not None and maturity > first:
        end = maturity
    now = min(today, end)
    return sorted({first, now, end, *_month_starts(first, now), *_month_starts(now, end)})


def _month_starts(start: date, end: date) -> list[date]:
    month, last = YearMonth.from_date(start).shift(1), YearMonth.from_date(end)
    count = (last.year - month.year) * 12 + last.month - month.month + 1
    step = max(1, -(-count // MAX_CURVE_POINTS))
    return [month.shift(i).first_day() for i in range(0, count, step)]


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
    history: tuple[tuple[date, Money], ...] = ()  # fim de cada mês, pela quantidade de hoje


def treasury_quote(
    view: HoldingView,
    prices: Mapping[TreasuryKey, TreasuryPrice],
    history: Callable[[TreasuryKey], Sequence[tuple[date, Decimal]]] | None = None,
) -> TreasuryQuote | None:
    """Valor de hoje pelo PU de resgate público x quantidade; `None` sem o título."""
    if view.treasury is None or view.maturity_date is None:
        return None
    bond, quantity = view.treasury
    price = prices.get((bond, view.maturity_date))
    if price is None:
        return None
    months = () if history is None else history((bond, view.maturity_date))
    return TreasuryQuote(
        value=treasury_value(price.redemption_price, quantity),
        price=price,
        history=tuple((day, treasury_value(unit, quantity)) for day, unit in months),
    )
