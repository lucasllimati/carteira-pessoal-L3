"""Quanto o preço de um ativo variou em 7, 30, 60, 90 dias e 12 meses, e os pontos do gráfico
pequeno da lista de posições.

- Variação = último fechamento conhecido ÷ fechamento no começo da janela - 1, em %. O começo é
  o último pregão até `hoje - N dias` (fim de semana e feriado usam o pregão anterior, até
  `HISTORY_SLACK_DAYS` antes). Hoje não entra: a variação do dia vem da cotação.
- Preço da época, sem ajuste (ADR 0006): um pregão com variação de 30% ou mais dentro da janela
  parece desdobramento ou grupamento, e a janela fica sem número e sem gráfico, como em
  `price_range`. A oscilação (`volatility`) segue a mesma regra. Proventos não entram: é a
  variação do preço, não a rentabilidade.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from itertools import pairwise

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.price_range import HISTORY_SLACK_DAYS, Unavailable, has_jump

TREND_WINDOWS: tuple[int, ...] = (7, 30, 60, 90, 365)
CHART_WINDOWS: tuple[int, ...] = (30, 90, 365)
MAX_POINTS = 60  # pontos por gráfico pequeno: acima disso, um a cada tantos pregões
DAILY_DAYS = 90  # `price_path`: até aqui, todos os pregões
OLDER_STEP = 3
# Pregões num ano, para a oscilação de cada dia virar anual; menos que `MIN_DAILY` não diz nada.
TRADING_DAYS = Decimal(252)
MIN_DAILY = 60
_HUNDRED = Decimal(100)
_CENT = Decimal("0.01")

type Close = tuple[date, Decimal]


@dataclass(frozen=True, slots=True)
class WindowChange:
    days: int
    change_pct: Decimal | None = None
    since: date | None = None  # o pregão de onde a conta parte
    unavailable: Unavailable | None = None


@dataclass(frozen=True, slots=True)
class PriceTrend:
    last: Close
    changes: tuple[WindowChange, ...]
    points: tuple[Close, ...]
    # Quanto o preço costuma oscilar em um ano, em %, pelos pregões da janela do gráfico.
    volatility: Decimal | None = None


def price_trend(closes: Mapping[date, Decimal], today: date, *, chart: int) -> PriceTrend | None:
    """`closes`: dia -> fechamento. `chart`: dias do gráfico. `None` sem nenhum fechamento."""
    ordered = sorted((day, close) for day, close in closes.items() if day < today and close > 0)
    if not ordered:
        return None
    changes = tuple(_change(ordered, today, days) for days in TREND_WINDOWS)
    start = today - timedelta(days=chart)
    inside = [(day, close) for day, close in ordered if day >= start]
    if has_jump(ordered, start):
        return PriceTrend(ordered[-1], changes, ())
    return PriceTrend(ordered[-1], changes, _thin(inside), volatility(inside))


def volatility(closes: Sequence[Close]) -> Decimal | None:
    """Desvio-padrão da variação de cada pregão, levado a um ano (raiz de 252), em %."""
    if len(closes) <= MIN_DAILY:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        steps = [after / before - 1 for (_, before), (_, after) in pairwise(closes)]
        mean = sum(steps, Decimal(0)) / len(steps)
        variance = sum(((step - mean) ** 2 for step in steps), Decimal(0)) / (len(steps) - 1)
        yearly = (variance * TRADING_DAYS).sqrt() * _HUNDRED
        return yearly.quantize(_CENT, rounding=ROUND_HALF_EVEN)


def _change(ordered: list[Close], today: date, days: int) -> WindowChange:
    start = today - timedelta(days=days)
    last_day, last = ordered[-1]
    if last_day <= start:
        return WindowChange(days, unavailable=Unavailable.NO_DATA)
    before = [
        (day, close)
        for day, close in ordered
        if start - timedelta(days=HISTORY_SLACK_DAYS) <= day <= start
    ]
    if not before:
        return WindowChange(days, unavailable=Unavailable.SHORT_HISTORY)
    since, base = before[-1]
    if has_jump(ordered, since + timedelta(days=1)):
        return WindowChange(days, unavailable=Unavailable.POSSIBLE_SPLIT)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        pct = ((last / base - 1) * _HUNDRED).quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return WindowChange(days, pct, since)


@dataclass(frozen=True, slots=True)
class PricePath:
    """A variação de cada janela e o caminho do preço na maior delas: um gráfico por período,
    cortado na tela sem pedir de novo."""

    changes: tuple[WindowChange, ...] = ()
    points: tuple[Close, ...] = ()


def price_path(closes: Mapping[date, Decimal], today: date, windows: Sequence[int]) -> PricePath:
    """Todos os pregões dos últimos `DAILY_DAYS` dias e, antes deles, um a cada
    `OLDER_STEP`: detalhe onde o período é curto, poucos pontos onde é longo."""
    ordered = sorted((day, close) for day, close in closes.items() if day < today and close > 0)
    if not ordered:
        return PricePath()
    start, recent = today - timedelta(days=max(windows)), today - timedelta(days=DAILY_DAYS)
    older = [point for point in ordered if start <= point[0] < recent]
    points = (*reversed(older[::-1][::OLDER_STEP]), *(p for p in ordered if p[0] >= recent))
    return PricePath(tuple(_change(ordered, today, days) for days in windows), points)


def _thin(points: Sequence[Close]) -> tuple[Close, ...]:
    """No máximo `MAX_POINTS`, sempre com o último pregão."""
    step = -(-len(points) // MAX_POINTS) or 1
    return tuple(reversed(points[::-1][::step]))
