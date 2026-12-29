"""O IOF que o cartão cobra à parte, junto da compra no exterior que o causou.

- Mesma conta, até 2 dias entre os dois, e o IOF entre 2,5% e 7% da compra. É uma faixa para
  desconfiar, não a alíquota: ela já mudou várias vezes, e o banco arredonda.
- O nome da loja no texto do IOF decide. Sem ele, só há par quando uma única compra serve.
- Cada IOF e cada compra entram num par só. Quem confirma é a pessoa.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

MAX_DAYS = 2
LOWEST, HIGHEST = Decimal("0.025"), Decimal("0.07")
_IOF = re.compile(r"\bIOF\b")
_WORD = re.compile(r"[A-Z0-9]{3,}")
_COMMON = {
    *(
        "IOF",
        "COMPRA",
        "COMPRAS",
        "INTERNACIONAL",
        "INTERNACIONAIS",
        "EXTERIOR",
        "TRANSACAO",
        "TRANSACOES",
        "CARTAO",
        "CREDITO",
        "DEBITO",
        "COBRANCA",
        "IMPOSTO",
        "OPERACAO",
        "OPERACOES",
        "SOBRE",
        "REF",
        "REFERENTE",
        "EXT",
        "INTER",
        "DAS",
        "DOS",
    ),
}


@dataclass(frozen=True, slots=True)
class Charge:
    id: uuid.UUID
    account_id: uuid.UUID
    day: date
    amount: Decimal  # negativo
    text: str  # normalizado


def is_foreign_tax(text: str) -> bool:
    return _IOF.search(text) is not None


def _fits(tax: Charge, purchase: Charge) -> bool:
    return (
        tax.account_id == purchase.account_id
        and abs((tax.day - purchase.day).days) <= MAX_DAYS
        and LOWEST <= tax.amount / purchase.amount <= HIGHEST
    )


def pair_taxes(charges: Sequence[Charge]) -> dict[uuid.UUID, uuid.UUID]:
    """IOF → a compra dele."""
    taxes = [one for one in charges if is_foreign_tax(one.text)]
    purchases = [one for one in charges if not is_foreign_tax(one.text)]
    pairs: dict[uuid.UUID, uuid.UUID] = {}
    used: set[uuid.UUID] = set()
    unnamed = []
    for tax in taxes:
        store = set(_WORD.findall(tax.text)) - _COMMON
        fitting = [one for one in purchases if _fits(tax, one)]
        named = [one for one in fitting if store & set(_WORD.findall(one.text))]
        named = [one for one in named if one.id not in used]
        if named:
            best = min(named, key=lambda one: (abs((one.day - tax.day).days), str(one.id)))
            pairs[tax.id] = best.id
            used.add(best.id)
        elif not store:
            unnamed.append((tax, fitting))
    for tax, fitting in unnamed:
        free = [one for one in fitting if one.id not in used]
        if len(free) == 1:
            pairs[tax.id] = free[0].id
            used.add(free[0].id)
    return pairs
