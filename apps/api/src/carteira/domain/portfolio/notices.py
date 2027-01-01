"""Comunicados oficiais das empresas e dos fundos (ADR 0060): o que é cada um e de quem é."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Protocol

MAX_KEY, MAX_TITLE, MAX_URL = 90, 200, 400
CODE_LENGTH = 4  # PETR3 e PETR4 são da mesma empresa


class NoticeKind(StrEnum):
    RELEVANT = "relevant"
    RESULTS = "results"
    REPORT = "report"
    MEETING = "meeting"
    PRESENTATION = "presentation"
    HOLDERS = "holders"
    OFFER = "offer"
    OTHER = "other"


class NoticeStatus(StrEnum):
    SEEN = "seen"
    LATER = "later"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class Notice:
    key: str  # o número do documento na origem: não muda de uma leitura para outra
    day: date  # entregue à CVM
    kind: NoticeKind
    title: str
    url: str
    event_day: date | None = None  # dia da assembleia, quando marcada para depois da entrega


class NoticeProvider(Protocol):
    def notices(self) -> Mapping[str, Sequence[Notice]]:
        """Código de 4 letras → comunicados; vazio = fonte fora do ar."""
        ...
