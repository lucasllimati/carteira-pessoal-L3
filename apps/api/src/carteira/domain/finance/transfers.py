"""Transferências sugeridas: o mesmo valor saindo de uma conta e entrando em outra, em
até 3 dias. Cada lançamento entra num par só, com a data mais próxima; a pessoa confirma.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

MAX_DAYS = 3


@dataclass(frozen=True, slots=True)
class Movement:
    id: uuid.UUID
    account_id: uuid.UUID
    day: date
    amount: Decimal  # saída negativa


def suggest_transfers(
    movements: Sequence[Movement], max_days: int = MAX_DAYS
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Pares (saída, entrada), sem repetir lançamento, na ordem das saídas por data."""
    incoming: dict[Decimal, list[Movement]] = {}
    for item in movements:
        if item.amount > 0:
            incoming.setdefault(item.amount, []).append(item)
    used: set[uuid.UUID] = set()
    pairs: list[tuple[uuid.UUID, uuid.UUID]] = []
    for out in sorted((m for m in movements if m.amount < 0), key=lambda m: (m.day, str(m.id))):
        candidates = [
            item
            for item in incoming.get(-out.amount, [])
            if item.id not in used
            and item.account_id != out.account_id
            and abs((item.day - out.day).days) <= max_days
        ]
        if not candidates:
            continue
        best = min(candidates, key=lambda m: (abs((m.day - out.day).days), m.day, str(m.id)))
        used.add(best.id)
        pairs.append((out.id, best.id))
    return pairs
