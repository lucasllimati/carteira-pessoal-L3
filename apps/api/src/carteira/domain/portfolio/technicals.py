"""Gráfico de um ativo com os indicadores mais usados, sobre o fechamento diário (ADR 0062).

- **Médias** simples de 20, 50 e 200 pregões; **bandas de Bollinger**: a média de 20 mais e
  menos dois desvios-padrão (da população); **IFR** de 14 pregões, com a suavização de Wilder.
- Cada indicador começa quando há pregões suficientes: antes disso fica vazio, nunca estimado.
- O preço é o da época, sem ajuste (ADR 0006). Depois de um salto de 30% ou mais num pregão
  (possível desdobramento), o gráfico recomeça: uma média que juntasse os dois lados mentiria.
- Descreve o preço; não diz o que fazer.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.price_range import has_jump

AVERAGES = (20, 50, 200)
BAND_SESSIONS = 20
BAND_WIDTH = 2
RSI_SESSIONS = 14
# Dias corridos lidos antes do período, para a média de 200 pregões já existir no começo dele.
WARM_UP_DAYS = 320
MAX_POINTS = 400
_HUNDRED = Decimal(100)


@dataclass(frozen=True, slots=True)
class ChartPoint:
    day: date
    close: Decimal
    averages: tuple[Decimal | None, ...]  # na ordem de `AVERAGES`
    lower: Decimal | None
    upper: Decimal | None
    rsi: Decimal | None


@dataclass(frozen=True, slots=True)
class Chart:
    points: tuple[ChartPoint, ...]
    restarted_on: date | None  # o pregão do último salto, se encurtou o que se vê


def _after_jump(ordered: list[tuple[date, Decimal]]) -> int:
    """Onde começa o trecho depois do último salto; 0 sem salto."""
    for index in range(len(ordered) - 1, 0, -1):
        if has_jump(ordered[index - 1 : index + 1], ordered[index][0]):
            return index
    return 0


def _average(values: Sequence[Decimal], index: int, size: int) -> Decimal | None:
    if index + 1 < size:
        return None
    return sum(values[index + 1 - size : index + 1], Decimal(0)) / size


def _rsi(values: Sequence[Decimal]) -> list[Decimal | None]:
    found: list[Decimal | None] = [None] * len(values)
    gains = losses = Decimal(0)
    for index in range(1, len(values)):
        move = values[index] - values[index - 1]
        up, down = max(move, Decimal(0)), max(-move, Decimal(0))
        if index <= RSI_SESSIONS:
            gains += up / RSI_SESSIONS
            losses += down / RSI_SESSIONS
        else:
            gains = (gains * (RSI_SESSIONS - 1) + up) / RSI_SESSIONS
            losses = (losses * (RSI_SESSIONS - 1) + down) / RSI_SESSIONS
        # Preço parado nos 14 pregões: não há força a medir.
        if index >= RSI_SESSIONS and gains + losses > 0:
            found[index] = _HUNDRED * gains / (gains + losses)
    return found


def technical_chart(closes: Mapping[date, Decimal], today: date, days: int) -> Chart:
    """`closes` com `WARM_UP_DAYS` antes do período; só os últimos `days` dias são devolvidos."""
    ordered = sorted((day, close) for day, close in closes.items() if day < today and close > 0)
    start = today - timedelta(days=days)
    cut = _after_jump(ordered)
    restarted = ordered[cut][0] if cut and ordered[cut][0] > start else None
    ordered = ordered[cut:]
    values = [close for _, close in ordered]
    points: list[ChartPoint] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        strength = _rsi(values)
        for index, (day, close) in enumerate(ordered):
            if day < start:
                continue
            middle = _average(values, index, BAND_SESSIONS)
            spread = None
            if middle is not None:
                window = values[index + 1 - BAND_SESSIONS : index + 1]
                variance = sum(((v - middle) ** 2 for v in window), Decimal(0)) / BAND_SESSIONS
                spread = variance.sqrt() * BAND_WIDTH
            points.append(
                ChartPoint(
                    day,
                    close,
                    tuple(_average(values, index, size) for size in AVERAGES),
                    None if middle is None or spread is None else middle - spread,
                    None if middle is None or spread is None else middle + spread,
                    strength[index],
                )
            )
    step = -(-len(points) // MAX_POINTS) or 1
    return Chart(tuple(reversed(points[::-1][::step])), restarted)
