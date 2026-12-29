"""Rentabilidade ponderada no tempo (TWR) e índices de comparação (ADR 0015).

Entre dois pontos da série de valor (`value_history`):

    r = (valor_final + proventos_do_período + vendas) ÷ (valor_inicial + compras) - 1

- Compras (com custos, e a subscrição paga) entram no começo do período; vendas
  (líquidas de custos) no fim. Vender tudo num dia de queda dá a queda do dia, não -100%;
  um aporte grande sobre uma base pequena não vira ganho.
- Proventos são retorno; bonificação, desdobro e grupamento não são fluxo.
- Sem base (nada investido e nada comprado), o período não rende. A série começa no
  primeiro ponto com valor, em 100.
- Ganho em dinheiro (`monthly_gains`, `yearly_gains`): entre dois pontos,
  `valor_final - valor_inicial - compras + vendas + proventos`; o aporte não é ganho, e a
  venda devolve à conta o que saiu do valor. O primeiro ponto com valor é o ponto de partida.
- Queda (`drawdown`): quanto o índice está abaixo do maior valor até ali, em %.
- Índices de comparação nos mesmos dias, em 100 no primeiro: CDI composto dia a dia
  (taxa do dia vale até o dia seguinte), IPCA mês a mês depois do mês de início e um
  índice de fechamentos (Ibovespa, dólar, S&P 500) pelo último fechamento até o dia.
  O S&P 500 em reais é o fechamento vezes o dólar do mesmo dia (ou o último até 5 dias antes).
- Carteira inteira em reais (ADR 0019): a parte em dólar entra pela PTAX de venda de cada
  dia (ou a última até `PTAX_MAX_AGE` antes), nunca pela taxa de hoje. Compras e vendas
  usam a PTAX do dia do negócio; proventos, a do ponto em que chegaram (viram caixa e
  não são reavaliados). Dia que só um mercado tem segue com o último valor do outro.
"""

from bisect import bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
from itertools import pairwise

from carteira.domain.calendar import YearMonth
from carteira.domain.holdings import HoldingMark
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry, Trade, TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.value_history import ValuePoint

_HUNDRED = Decimal(100)
_RATE_AGE = timedelta(days=5)
# Acima disso é dado estragado na fonte: fica de fora para não derrubar o relatório.
_INDEX_CEILING = Decimal("1E+12")
_ZERO = Decimal(0)
_SLACK = timedelta(days=7)  # CDI: começo e fim podem cair num feriado longo
_MAX_GAP = timedelta(days=10)
_IPCA_LAG_MONTHS = 3
# Fins de semana, feriados longos e a PTAX de hoje ainda não publicada cabem numa semana.
PTAX_MAX_AGE = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class Flows:
    """Dinheiro que entrou (compras) e saiu (vendas líquidas) da carteira num dia."""

    buys: Decimal
    sales: Decimal


@dataclass(frozen=True, slots=True)
class ReturnPoint:
    day: date
    index: Decimal  # base 100 no primeiro ponto
    drawdown: Decimal  # % abaixo do pico (≤ 0)


@dataclass(frozen=True, slots=True)
class MonthReturn:
    month: YearMonth
    pct: Decimal


_SATURDAY = 5


def _next_weekday(day: date) -> date:
    day += timedelta(days=1)
    while day.weekday() >= _SATURDAY:
        day += timedelta(days=1)
    return day


def cash_flows(
    entries: Iterable[LedgerEntry], currency: Currency, include: Callable[[str], bool]
) -> dict[date, Flows]:
    """Compras e vendas por dia, na moeda, dos ativos escolhidos.

    A amortização é dinheiro que volta, no dia útil seguinte à data com: é quando a cota
    passa a valer menos. Sem isso a devolução pareceria perda."""
    buys: dict[date, Decimal] = {}
    sales: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for entry in entries:
            if not include(entry.ticker):
                continue
            if isinstance(entry, Trade) and entry.unit_price.currency is currency:
                gross = entry.quantity * entry.unit_price.amount
                if entry.side is TradeSide.BUY:
                    buys[entry.trade_date] = (
                        buys.get(entry.trade_date, _ZERO) + gross + entry.fees.amount
                    )
                else:
                    sales[entry.trade_date] = (
                        sales.get(entry.trade_date, _ZERO) + gross - entry.fees.amount
                    )
            elif (
                isinstance(entry, CorporateEvent)
                and entry.kind is CorporateEventKind.SUBSCRIPTION
                and entry.currency is currency
                and entry.unit_cost is not None
            ):
                paid = entry.quantity * entry.unit_cost.amount
                buys[entry.event_date] = buys.get(entry.event_date, _ZERO) + paid
            elif (
                isinstance(entry, CorporateEvent)
                and entry.kind is CorporateEventKind.AMORTIZATION
                and entry.currency is currency
            ):
                day = _next_weekday(entry.event_date)
                sales[day] = sales.get(day, _ZERO) - entry.added_cost.amount
    return {
        day: Flows(buys.get(day, _ZERO), sales.get(day, _ZERO)) for day in sorted({*buys, *sales})
    }


def with_holdings(
    points: Sequence[ValuePoint],
    flows: Mapping[date, Flows],
    holdings: Iterable[Sequence[HoldingMark]],
) -> tuple[list[ValuePoint], dict[date, Flows]]:
    """A carteira inteira: soma a cada ponto o valor dos investimentos acompanhados pelo
    valor (o do último movimento até a data) e junta aportes e resgates aos fluxos.

    O rendimento da renda fixa aparece no dia do saldo informado (ou do resgate acima do
    valor), que é quando ele fica conhecido.
    """
    extra = [_ZERO] * len(points)
    merged = {day: (f.buys, f.sales) for day, f in flows.items()}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for marks in holdings:
            days = [m.day for m in marks]
            for i, p in enumerate(points):
                at = bisect_right(days, p.point_date)
                if at:
                    extra[i] += marks[at - 1].value
            for m in marks:
                if m.deposited or m.withdrawn:
                    buys, sales = merged.get(m.day, (_ZERO, _ZERO))
                    merged[m.day] = (buys + m.deposited, sales + m.withdrawn)
        joined = [
            replace(p, market_value=Money(p.market_value.amount + extra[i], p.currency))
            for i, p in enumerate(points)
        ]
    return joined, {day: Flows(*merged[day]) for day in sorted(merged)}


def time_weighted(points: Sequence[ValuePoint], flows: Mapping[date, Flows]) -> list[ReturnPoint]:
    """Índice da carteira (base 100) a partir do primeiro ponto com valor."""
    start = next((i for i, p in enumerate(points) if p.market_value.amount > 0), None)
    if start is None:
        return []
    days = sorted(d for d in flows if d > points[start].point_date)
    cursor = 0
    index = peak = _HUNDRED
    result = [ReturnPoint(points[start].point_date, index, _ZERO)]
    pending = _ZERO  # provento recebido sem base (depois de vender tudo): entra no próximo
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for before, after in zip(points[start:], points[start + 1 :], strict=False):
            buys = sales = _ZERO
            while cursor < len(days) and days[cursor] <= after.point_date:
                buys += flows[days[cursor]].buys
                sales += flows[days[cursor]].sales
                cursor += 1
            base = before.market_value.amount + buys
            income = after.income.amount - before.income.amount
            if base > 0:
                index *= (after.market_value.amount + income + pending + sales) / base
                pending = _ZERO
            else:
                pending += income
            peak = max(peak, index)
            result.append(ReturnPoint(after.point_date, index, (index / peak - 1) * _HUNDRED))
    return result


def max_drawdown(points: Sequence[ReturnPoint]) -> Decimal:
    """A maior queda desde um pico, em % (0 sem queda)."""
    return min((p.drawdown for p in points), default=_ZERO)


def monthly_returns(points: Sequence[ReturnPoint]) -> list[MonthReturn]:
    """Rentabilidade de cada mês: último índice do mês contra o do mês anterior (o
    primeiro mês contra a base 100)."""
    last: dict[YearMonth, Decimal] = {}
    for p in points:
        last[YearMonth.from_date(p.day)] = p.index
    result = []
    previous = _HUNDRED
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for month in sorted(last):
            if previous:  # depois de o índice chegar a zero (baixa total), não há %
                result.append(MonthReturn(month, (last[month] / previous - 1) * _HUNDRED))
            previous = last[month]
    return result


@dataclass(frozen=True, slots=True)
class YearReturn:
    year: int
    pct: Decimal


def yearly_returns(points: Sequence[ReturnPoint]) -> list[YearReturn]:
    """Rentabilidade de cada ano: último índice do ano contra o do ano anterior (o
    primeiro ano contra a base 100)."""
    last: dict[int, Decimal] = {}
    for p in points:
        last[p.day.year] = p.index
    result = []
    previous = _HUNDRED
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for year in sorted(last):
            if previous:
                result.append(YearReturn(year, (last[year] / previous - 1) * _HUNDRED))
            previous = last[year]
    return result


@dataclass(frozen=True, slots=True)
class MonthGain:
    month: YearMonth
    gain: Decimal  # tudo: valorização, resultado das vendas e proventos
    income: Decimal  # a parte que veio de proventos


@dataclass(frozen=True, slots=True)
class YearGain:
    year: int
    gain: Decimal
    income: Decimal


def monthly_gains(points: Sequence[ValuePoint], flows: Mapping[date, Flows]) -> list[MonthGain]:
    """Ganho em dinheiro de cada mês, desde o primeiro ponto com valor."""
    totals: dict[YearMonth, tuple[Decimal, Decimal]] = {}
    for day, gain, income in _gains(points, flows):
        month = YearMonth.from_date(day)
        before = totals.get(month, (_ZERO, _ZERO))
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            totals[month] = (before[0] + gain, before[1] + income)
    return [MonthGain(m, *totals[m]) for m in sorted(totals)]


def yearly_gains(points: Sequence[ValuePoint], flows: Mapping[date, Flows]) -> list[YearGain]:
    """Ganho em dinheiro de cada ano: a soma dos meses."""
    totals: dict[int, tuple[Decimal, Decimal]] = {}
    for month in monthly_gains(points, flows):
        before = totals.get(month.month.year, (_ZERO, _ZERO))
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            totals[month.month.year] = (before[0] + month.gain, before[1] + month.income)
    return [YearGain(y, *totals[y]) for y in sorted(totals)]


def _gains(
    points: Sequence[ValuePoint], flows: Mapping[date, Flows]
) -> list[tuple[date, Decimal, Decimal]]:
    """(dia, ganho, proventos) de cada intervalo; o ponto de partida entra com zero."""
    start = next((i for i, p in enumerate(points) if p.market_value.amount > 0), None)
    if start is None:
        return []
    days = sorted(d for d in flows if d > points[start].point_date)
    cursor = 0
    result = [(points[start].point_date, _ZERO, _ZERO)]
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for before, after in pairwise(points[start:]):
            buys = sales = _ZERO
            while cursor < len(days) and days[cursor] <= after.point_date:
                buys += flows[days[cursor]].buys
                sales += flows[days[cursor]].sales
                cursor += 1
            income = after.income.amount - before.income.amount
            change = after.market_value.amount - before.market_value.amount
            result.append((after.point_date, change - buys + sales + income, income))
    return result


def _covers(rates: Sequence[date], first: date, last: date) -> bool:
    """O CDI cobre os dias: começa até `_SLACK` depois do primeiro, vai até `_SLACK` antes
    do último e não tem buraco maior que `_MAX_GAP` (feriados e fins de semana cabem)."""
    inside = [d for d in rates if first - _SLACK <= d <= last]
    if not inside or inside[0] > first + _SLACK or inside[-1] < last - _SLACK:
        return False
    return all(b - a <= _MAX_GAP for a, b in pairwise(inside))


def rate_index(days: Sequence[date], daily_rates: Mapping[date, Decimal]) -> list[Decimal | None]:
    """CDI em base 100: a taxa (% ao dia) de cada dia útil vale até o dia seguinte. Sem
    cobertura (começo depois da carteira, buraco no meio), não há comparação: `None`."""
    ordered = sorted(daily_rates)
    if not days or not _covers(ordered, days[0], days[-1]):
        return [None] * len(days)
    result: list[Decimal | None] = []
    factor = Decimal(1)
    cursor = 0
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        while cursor < len(ordered) and ordered[cursor] < days[0]:
            cursor += 1
        for day in days:
            while cursor < len(ordered) and ordered[cursor] < day:
                factor *= 1 + daily_rates[ordered[cursor]] / _HUNDRED
                cursor += 1
            result.append(factor * _HUNDRED)
    return result


def monthly_index(
    days: Sequence[date], monthly: Mapping[YearMonth, Decimal]
) -> list[Decimal | None]:
    """IPCA em base 100: cada mês depois do de início entra inteiro no ponto do mês; mês
    ainda sem dado repete o último índice. Mês faltando no meio: sem comparação (`None`)."""
    if not days:
        return []
    begin = YearMonth.from_date(days[0])
    months = sorted(m for m in monthly if begin < m <= YearMonth.from_date(days[-1]))
    # O IPCA sai com uns 40 dias de atraso; mais que três meses sem dado no fim é falta
    # de dado (busca cortada), não atraso: sem comparação.
    required = YearMonth.from_date(days[-1]).shift(-_IPCA_LAG_MONTHS)
    if required > begin and (not months or months[-1] < required):
        return [None] * len(days)
    expected = begin.next()
    for month in months:
        if month != expected:
            return [None] * len(days)
        expected = month.next()
    result: list[Decimal | None] = []
    factor = Decimal(1)
    cursor = 0
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day in days:
            current = YearMonth.from_date(day)
            while cursor < len(months) and months[cursor] <= current:
                factor *= 1 + monthly[months[cursor]] / _HUNDRED
                cursor += 1
            result.append(factor * _HUNDRED)
    return result


def period_pct(values: Sequence[Decimal | None]) -> Decimal | None:
    """% do primeiro ao último valor conhecido; sem o primeiro ponto (o índice começou
    depois da carteira), não compara."""
    known = [v for v in values if v is not None]
    if not values or values[0] is None or len(known) < 2 or not known[0]:  # noqa: PLR2004
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (known[-1] / known[0] - 1) * _HUNDRED


def total_return(
    closes: Mapping[date, Decimal],
    splits: Iterable[tuple[date, Fraction]],
    dividends: Iterable[tuple[date, Decimal]],
) -> dict[date, Decimal]:
    """Quanto vale, em cada fechamento, uma ação comprada no primeiro dia: os desdobramentos
    mudam a quantidade e os proventos (brutos, por ação da época) compram mais ações no
    primeiro fechamento a partir da data-ex. Sem isso, um desdobramento pareceria queda."""
    days = sorted(closes)
    split_events, paid = sorted(splits), sorted(dividends)
    result: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        shares = Decimal(1)
        previous: date | None = None
        for day in days:
            if previous is not None:
                # No mesmo dia, o provento já é por ação nova: o desdobramento vem antes.
                events: list[tuple[date, int, Decimal]] = [
                    (ex, 0, Decimal(ratio.numerator) / ratio.denominator)
                    for ex, ratio in split_events
                    if previous < ex <= day
                ]
                events += [(ex, 1, amount) for ex, amount in paid if previous < ex <= day]
                bought = Decimal(0)
                for _, kind, value in sorted(events):
                    if kind == 0:
                        shares *= value
                        bought *= value
                    else:
                        bought += shares * value / closes[day]
                shares += bought
            result[day] = shares * closes[day]
            previous = day
    return result


def converted_closes(
    closes: Mapping[date, Decimal], rates: Mapping[date, Decimal]
) -> dict[date, Decimal]:
    """Fechamentos em outra moeda: cada um vezes a cotação do dia (ou a última até `_RATE_AGE`
    antes). Dia sem cotação recente fica de fora."""
    known = sorted(rates)
    result: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day, close in closes.items():
            rate = _rate_on(known, rates, day, _RATE_AGE)
            if rate is not None:
                result[day] = close * rate
    return result


def _rate_on(
    known: Sequence[date], rates: Mapping[date, Decimal], day: date, max_age: timedelta
) -> Decimal | None:
    """A cotação do dia ou a última até `max_age` antes; nunca uma posterior."""
    position = bisect_right(known, day)
    if position and day - known[position - 1] <= max_age:
        return rates[known[position - 1]]
    return None


class _NoPtaxError(Exception):
    """Dia com dólar sem PTAX recente."""


def in_reais(
    brl: Sequence[ValuePoint],
    usd: Sequence[ValuePoint],
    brl_flows: Mapping[date, Flows],
    usd_flows: Mapping[date, Flows],
    ptax: Mapping[date, Decimal],
) -> tuple[list[ValuePoint], dict[date, Flows]] | None:
    """Série e fluxos da carteira inteira em reais, com o dólar pela PTAX datada.

    `None` quando algum dia com dólar (valor, provento ou negócio) não tem PTAX até
    `PTAX_MAX_AGE` antes: sem câmbio do dia, a soma não sai (nunca a taxa de hoje)."""
    if not usd and not usd_flows:
        return list(brl), dict(brl_flows)
    known = sorted(ptax)

    def rate(day: date) -> Decimal:
        found = _rate_on(known, ptax, day, PTAX_MAX_AGE)
        if found is None:
            raise _NoPtaxError
        return found

    try:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            # Proventos: cada aumento do acumulado entra pela PTAX do ponto em que chegou.
            usd_income: dict[date, Decimal] = {}
            received = previous = _ZERO
            for p in usd:
                if p.income.amount != previous:
                    received += (p.income.amount - previous) * rate(p.point_date)
                    previous = p.income.amount
                usd_income[p.point_date] = received
            by_brl = {p.point_date: p for p in brl}
            by_usd = {p.point_date: p for p in usd}
            points: list[ValuePoint] = []
            last_brl: ValuePoint | None = None
            last_usd: ValuePoint | None = None
            for day in sorted({*by_brl, *by_usd}):
                last_brl = by_brl.get(day, last_brl)
                last_usd = by_usd.get(day, last_usd)
                invested = market = income = _ZERO
                without = 0
                if last_brl is not None:
                    invested = last_brl.invested.amount
                    market = last_brl.market_value.amount
                    income = last_brl.income.amount
                    without = last_brl.without_price
                if last_usd is not None:
                    if last_usd.market_value.amount or last_usd.invested.amount:
                        fx = rate(day)
                        invested += last_usd.invested.amount * fx
                        market += last_usd.market_value.amount * fx
                    income += usd_income[last_usd.point_date]
                    without += last_usd.without_price
                points.append(
                    ValuePoint(
                        day,
                        Currency.BRL,
                        Money(invested, Currency.BRL),
                        Money(market, Currency.BRL),
                        Money(income, Currency.BRL),
                        without,
                    )
                )
            flows = dict(brl_flows)
            for day, flow in usd_flows.items():
                fx = rate(day)
                before = flows.get(day, Flows(_ZERO, _ZERO))
                flows[day] = Flows(before.buys + flow.buys * fx, before.sales + flow.sales * fx)
    except _NoPtaxError:
        return None
    return points, dict(sorted(flows.items()))


def close_index(days: Sequence[date], closes: Mapping[date, Decimal]) -> list[Decimal | None]:
    """Índice de fechamentos (Ibovespa) em base 100 no primeiro fechamento até o primeiro
    dia; antes de haver fechamento, `None`."""
    ordered = sorted(closes)
    result: list[Decimal | None] = []
    base: Decimal | None = None
    cursor = -1
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day in days:
            while cursor + 1 < len(ordered) and ordered[cursor + 1] <= day:
                cursor += 1
            if cursor < 0:
                result.append(None)
                continue
            close = closes[ordered[cursor]]
            if base is None:
                base = close
            value = close / base * _HUNDRED
            result.append(value if value < _INDEX_CEILING else None)
    return result
