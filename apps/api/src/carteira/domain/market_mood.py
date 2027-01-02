"""Medo e ganância no mercado de cripto: um índice público de 0 a 100 por dia (ADR 0064).

Descreve o humor do mercado; não diz o que fazer.
"""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol


class Mood(StrEnum):
    EXTREME_FEAR = "extreme_fear"
    FEAR = "fear"
    NEUTRAL = "neutral"
    GREED = "greed"
    EXTREME_GREED = "extreme_greed"


_STARTS = (25, 47, 55, 76)  # onde começa cada faixa depois da primeira


def mood_of(value: int) -> Mood:
    """As faixas de quem publica o índice."""
    return list(Mood)[bisect_right(_STARTS, value)]


@dataclass(frozen=True, slots=True)
class MoodDay:
    day: date
    value: int


class CryptoMoodProvider(Protocol):
    def days(self) -> tuple[MoodDay, ...]:
        """Os últimos dias, do mais antigo ao mais novo; vazio sem resposta."""
        ...
