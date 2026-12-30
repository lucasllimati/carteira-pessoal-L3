"""Faixa de preço de um ativo em janelas de dias: média, mínima e máxima dos fechamentos.

- Janela de `N` dias = os fechamentos dos últimos `N` dias corridos antes de hoje (hoje não
  entra: o fechamento de hoje ainda não existe, a cotação de agora é mostrada à parte).
- Média simples dos fechamentos (um por pregão), arredondada a centavos pelo meio para o par;
  mínima e máxima são de **fechamento**, não de intradia. Empate: vale o dia mais recente.
- O preço guardado é o **da época**, sem o ajuste de desdobramento (ADR 0006). Um pregão que
  varia 30% ou mais sobre o anterior parece desdobramento ou grupamento; a janela que contém
  esse salto é recusada (`possible_split`) em vez de misturar dois preços que não se comparam.
  Sem a lista de eventos de cada ativo, não dá para corrigir: ficar sem número é melhor que
  um número errado. Bonificações pequenas (menos de 30%) passam e distorcem a faixa até o
  tamanho delas.
- Histórico mais curto que a janela (ativo novo, cache incompleto) recusa a janela
  (`short_history`): uma "média de 120 dias" de 25 pregões enganaria. A folga de sete dias
  cobre fim de semana e feriado no começo da janela.
- Buraco no meio também recusa (`few_sessions`): com menos de 70% dos pregões esperados (dias
  úteis da janela, feriados nacionais fora), a média e a mínima descreveriam outro período.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum
from itertools import pairwise

from carteira.domain.fixed_income import business_days
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

WINDOWS: tuple[int, ...] = (30, 60, 90, 120, 180, 365)
SPLIT_JUMP = Decimal("0.30")
HISTORY_SLACK_DAYS = 7
MIN_SESSIONS_PCT = 70
_CENT = Decimal("0.01")


class Unavailable(StrEnum):
    NO_DATA = "no_data"
    SHORT_HISTORY = "short_history"
    FEW_SESSIONS = "few_sessions"
    POSSIBLE_SPLIT = "possible_split"


@dataclass(frozen=True, slots=True)
class WindowRange:
    """A faixa de uma janela; recusada, só `days` e `unavailable` têm valor."""

    days: int
    average: Decimal | None = None
    low: Decimal | None = None
    low_date: date | None = None
    high: Decimal | None = None
    high_date: date | None = None
    sessions: int = 0
    unavailable: Unavailable | None = None


def price_ranges(
    closes: Mapping[date, Decimal], today: date, windows: Sequence[int] = WINDOWS
) -> list[WindowRange]:
    """Uma faixa por janela, na ordem pedida. `closes`: dia -> fechamento, em qualquer ordem."""
    ordered = sorted((day, close) for day, close in closes.items() if day < today)
    first_known = ordered[0][0] if ordered else None
    return [_window(ordered, first_known, today, days) for days in windows]


def _window(
    ordered: list[tuple[date, Decimal]], first_known: date | None, today: date, days: int
) -> WindowRange:
    start = today - timedelta(days=days)
    inside = [(day, close) for day, close in ordered if day >= start]
    if not inside or first_known is None:
        return WindowRange(days, unavailable=Unavailable.NO_DATA)
    if first_known > start + timedelta(days=HISTORY_SLACK_DAYS):
        return WindowRange(days, unavailable=Unavailable.SHORT_HISTORY)
    if len(inside) * 100 < business_days(start, today) * MIN_SESSIONS_PCT:
        return WindowRange(days, unavailable=Unavailable.FEW_SESSIONS)
    if has_jump(ordered, start):
        return WindowRange(days, unavailable=Unavailable.POSSIBLE_SPLIT)
    low_date, low = inside[0]
    high_date, high = inside[0]
    for day, close in inside:
        if close <= low:
            low_date, low = day, close
        if close >= high:
            high_date, high = day, close
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        average = (sum((close for _, close in inside), Decimal(0)) / len(inside)).quantize(
            _CENT, rounding=ROUND_HALF_EVEN
        )
    return WindowRange(days, average, low, low_date, high, high_date, len(inside))


def has_jump(ordered: list[tuple[date, Decimal]], start: date) -> bool:
    """Algum pregão da janela (contado com o anterior, mesmo antes dela) variou 30% ou mais."""
    for (_, before), (day, close) in pairwise(ordered):
        if day >= start and before > 0:
            with localcontext(DOMAIN_DECIMAL_CONTEXT):
                if abs(close / before - 1) >= SPLIT_JUMP:
                    return True
    return False
