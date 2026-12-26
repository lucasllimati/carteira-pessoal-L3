"""Que compras um resgate da caixinha pagou: sugestões para a pessoa confirmar.

Quem tira da caixinha para pagar algo tira o valor da compra, ou a soma de algumas, no mesmo
dia ou perto dele. Primeiro vale a soma exata, com menos compras; depois a parecida, com folga
menor quando são várias (somar qualquer coisa quase sempre chega perto de qualquer valor).
"""

import itertools
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

# Dias entre o resgate e a compra (positivo: a compra veio depois).
DAYS = range(-2, 5)
MAX_TOGETHER = 4
_NEAREST = 14
# Folga: (limite em reais, fração do resgate).
_ONE = (Decimal(20), Decimal("0.10"))
_MANY = (Decimal(5), Decimal("0.02"))


@dataclass(frozen=True, slots=True)
class Movement:
    id: uuid.UUID
    on: date
    amount: Decimal  # positivo


def _fits(total: Decimal, wanted: Decimal, size: int) -> bool:
    limit, share = _ONE if size == 1 else _MANY
    return abs(total - wanted) <= min(limit, wanted * share)


def _best(taken: Movement, spends: Sequence[Movement], *, exact: bool) -> tuple[Movement, ...]:
    near = sorted(
        (s for s in spends if (s.on - taken.on).days in DAYS),
        key=lambda s: (abs((s.on - taken.on).days), (s.on - taken.on).days < 0, str(s.id)),
    )[:_NEAREST]
    for size in range(1, MAX_TOGETHER + 1):
        found = [
            (abs(total - taken.amount), index, group)
            for index, group in enumerate(itertools.combinations(near, size))
            if (total := sum((s.amount for s in group), Decimal(0))) == taken.amount
            or (not exact and _fits(total, taken.amount, size))
        ]
        if found:
            return min(found, key=lambda option: option[:2])[2]
    return ()


def suggest_uses(
    withdrawals: Sequence[Movement], spends: Sequence[Movement]
) -> dict[uuid.UUID, tuple[uuid.UUID, ...]]:
    """Por resgate, as compras. Uma compra serve a um resgate só; as somas exatas escolhem
    antes, para uma parecida não tomar a compra delas."""
    free = {s.id: s for s in spends}
    found: dict[uuid.UUID, tuple[uuid.UUID, ...]] = {}
    for exact in (True, False):
        for taken in sorted(withdrawals, key=lambda w: (w.on, str(w.id))):
            if taken.id in found:
                continue
            group = _best(taken, list(free.values()), exact=exact)
            if group:
                found[taken.id] = tuple(s.id for s in group)
                for spend in group:
                    del free[spend.id]
    return found
