"""Qual entrada parece ser o pagamento de quem deve: pelo nome no texto do banco e pelo valor."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from carteira.domain.finance.text import normalize

_WORD = re.compile(r"[A-Z0-9]+")
_SHORT = 3  # "da", "de" e iniciais não dizem quem é


@dataclass(frozen=True, slots=True)
class Owed:
    key: UUID
    who: str
    amount: Decimal
    since: date  # antes disso não pode ser o pagamento
    partial: bool  # aceita uma parte (o de todo mês, não)


@dataclass(frozen=True, slots=True)
class Credit:
    key: UUID
    text: str
    amount: Decimal
    on: date


def _names(who: str) -> list[str]:
    return [word for word in _WORD.findall(normalize(who)) if len(word) >= _SHORT]


def payments(owed: Sequence[Owed], entries: Sequence[Credit]) -> dict[UUID, UUID]:
    """Devedor → entrada. Todas as palavras do nome têm de estar no texto, e o valor não pode
    passar do que falta. Cada entrada serve a um só; valor exato antes, depois a mais antiga."""
    words = {credit.key: set(_WORD.findall(normalize(credit.text))) for credit in entries}
    pairs = []
    for item in owed:
        names = _names(item.who)
        if not names:
            continue
        for credit in entries:
            exact = credit.amount == item.amount
            if (
                credit.on >= item.since
                and (exact or (item.partial and credit.amount < item.amount))
                and words[credit.key].issuperset(names)
            ):
                pairs.append((not exact, credit.on, str(credit.key), str(item.key), item, credit))
    found: dict[UUID, UUID] = {}
    used: set[UUID] = set()
    for *_, item, credit in sorted(pairs, key=lambda pair: pair[:4]):
        if item.key not in found and credit.key not in used:
            found[item.key] = credit.key
            used.add(credit.key)
    return found
