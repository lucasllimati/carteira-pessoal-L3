"""Onde pode estar a diferença entre a fatura do banco e a do app. Só mostra; nada muda.

- **O banco cobra mais:** a parcela prevista que ainda não chegou ou a compra que o app pôs na
  fatura vizinha, com o valor da diferença.
- **O app soma mais:** a compra repetida (mesmo valor e texto) ou uma compra desta fatura com o
  valor da diferença, que pode ser de outra.
"""

import uuid
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

type HintKind = Literal["installment", "neighbor", "repeated", "extra"]


@dataclass(frozen=True, slots=True)
class Purchase:
    id: uuid.UUID
    text: str
    amount: Decimal  # negativo é compra


@dataclass(frozen=True, slots=True)
class Hint:
    kind: HintKind
    text: str
    amount: Decimal
    id: uuid.UUID | None = None  # nulo na parcela que ainda não chegou


def hints(
    difference: Decimal,
    inside: Sequence[Purchase],
    neighbors: Sequence[Purchase],
    expected: Sequence[tuple[str, Decimal]],
) -> list[Hint]:
    """`difference`: banco menos app. `expected`: as parcelas previstas nesta fatura."""
    if difference > 0:
        late = [
            Hint("installment", text, amount) for text, amount in expected if -amount == difference
        ]
        return late + [
            Hint("neighbor", p.text, p.amount, p.id) for p in neighbors if -p.amount == difference
        ]
    if difference == 0:
        return []
    same = Counter((p.text, p.amount) for p in inside)
    return [
        Hint("repeated" if same[p.text, p.amount] > 1 else "extra", p.text, p.amount, p.id)
        for p in inside
        if p.amount == difference
    ]
