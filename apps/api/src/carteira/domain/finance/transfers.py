"""Transferências sugeridas: o mesmo valor saindo de uma conta e entrando em outra da
mesma moeda, em até 3 dias. Cada lançamento entra num par só, com a data mais próxima
(no empate, a anterior); a pessoa confirma.

Linear no número de lançamentos: as entradas ficam em filas por (moeda, valor, dia,
conta), e cada saída olha só os 7 dias da janela e as contas que existem nela (um extrato
hostil com milhares de valores iguais não vira trabalho quadrático).
"""

import uuid
from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

MAX_DAYS = 3


@dataclass(frozen=True, slots=True)
class Movement:
    id: uuid.UUID
    account_id: uuid.UUID
    day: date
    amount: Decimal  # saída negativa
    currency: str = "BRL"


def _offsets(max_days: int) -> list[int]:
    """0, -1, +1, -2, +2...: mais perto primeiro e, no empate, o dia anterior."""
    order = [0]
    for step in range(1, max_days + 1):
        order += [-step, step]
    return order


def suggest_transfers(
    movements: Sequence[Movement], max_days: int = MAX_DAYS
) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Pares (saída, entrada), sem repetir lançamento, na ordem das saídas por data."""
    queues: dict[tuple[str, Decimal, date], dict[uuid.UUID, deque[Movement]]] = {}
    for item in sorted((m for m in movements if m.amount > 0), key=lambda m: str(m.id)):
        by_account = queues.setdefault((item.currency, item.amount, item.day), {})
        by_account.setdefault(item.account_id, deque()).append(item)
    pairs: list[tuple[uuid.UUID, uuid.UUID]] = []
    offsets = _offsets(max_days)
    for out in sorted((m for m in movements if m.amount < 0), key=lambda m: (m.day, str(m.id))):
        for offset in offsets:
            accounts = queues.get((out.currency, -out.amount, out.day + timedelta(days=offset)))
            if not accounts:
                continue
            heads = [
                queue[0]
                for account_id, queue in accounts.items()
                if account_id != out.account_id and queue
            ]
            if heads:
                best = min(heads, key=lambda m: str(m.id))
                accounts[best.account_id].popleft()
                pairs.append((out.id, best.id))
                break
    return pairs
