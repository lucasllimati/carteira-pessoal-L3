"""O mesmo lançamento que já entrou duas vezes na conta, por caminhos diferentes.

- **De fontes diferentes** (digitado, banco conectado, arquivo): mesma conta e mesmo valor, no
  mesmo dia; com um digitado no par, a até 3 dias, porque a pessoa anota o dia da compra e o banco,
  o da cobrança.
- **Digitado duas vezes:** mesmo dia, valor e texto.
- **Do mesmo arquivo ou do mesmo banco nunca é repetido:** são dois gastos iguais de verdade.
- Só entra par com um lado que dá para apagar; o do arquivo sai desfazendo a importação.

Cada lançamento entra num par só, os mais próximos primeiro.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.domain.finance.typed import SAME_DAYS

MANUAL = "manual"
BANK = "bank"


@dataclass(frozen=True, slots=True)
class Known:
    id: uuid.UUID
    account_id: uuid.UUID
    day: date
    amount: Decimal
    source: str  # `manual`, `bank` ou o arquivo de onde veio
    text: str
    installment: tuple[int, int] | None = None


@dataclass(frozen=True, slots=True)
class Pair:
    keep: uuid.UUID
    drop: uuid.UUID  # o que dá para apagar; o digitado antes do que veio do banco


def _rank(item: Known) -> tuple[int, date, str]:
    """O que fica vem antes: arquivo, banco e só então o digitado (o mais antigo primeiro)."""
    return ({BANK: 1, MANUAL: 2}.get(item.source, 0), item.day, str(item.id))


def _same(a: Known, b: Known) -> bool:
    gap = abs((a.day - b.day).days)
    if a.installment and b.installment and a.installment != b.installment:
        return False
    if a.source == b.source:
        return a.source == MANUAL and gap == 0 and a.text == b.text
    if MANUAL in {a.source, b.source}:
        return gap <= SAME_DAYS
    return gap == 0 and BANK in {a.source, b.source}


def repeated(items: Iterable[Known]) -> list[Pair]:
    """Do mais novo ao mais antigo."""
    groups: dict[tuple[uuid.UUID, Decimal], list[Known]] = defaultdict(list)
    for item in items:
        groups[item.account_id, item.amount].append(item)
    found: list[tuple[date, Pair]] = []
    for group in groups.values():
        ordered = sorted(group, key=_rank)
        near = sorted(
            (abs((a.day - b.day).days), i, j)
            for i, a in enumerate(ordered)
            for j, b in enumerate(ordered[i + 1 :], i + 1)
            if _same(a, b)
        )
        used: set[int] = set()
        for _, i, j in near:
            if i not in used and j not in used:
                used |= {i, j}
                found.append((ordered[i].day, Pair(ordered[i].id, ordered[j].id)))
    found.sort(key=lambda one: (one[0], str(one[1].keep)), reverse=True)
    return [pair for _, pair in found]
