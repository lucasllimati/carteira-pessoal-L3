"""Qual lançamento do banco é o provento, o DARF ou o aporte. Só o valor exato serve.

- **Provento:** entrou o mesmo valor, de 1 dia antes a 5 dias depois do pagamento. Vários do
  mesmo dia podem cair juntos: vale a soma do dia inteiro.
- **DARF:** saiu o mesmo valor. Pago: até 3 dias da data informada. Em aberto: depois do mês de
  apuração.
- **Aporte:** saída com o texto de uma corretora. O valor não ajuda: o dinheiro vai antes e vira
  várias compras.

Com dois lançamentos possíveis, fica o mais perto da data; cada um serve a uma coisa só.
"""

import re
import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.finance.accounts import Institution

_BEFORE, _AFTER = timedelta(days=1), timedelta(days=5)
_BROKER_HOUSES = {Institution.RICO.value, Institution.XP.value}
_BROKER = re.compile(
    r"\b(CORRETORA|CCTVM|DTVM|CTVM|TESOURO DIRETO|XP INVEST\w*|RICO INVEST\w*|CLEAR|"
    r"BTG PACTUAL|INVESTIMENTOS?|AVENUE|NOMAD|TORO|GENIAL)\b"
)


@dataclass(frozen=True, slots=True)
class BankEntry:
    id: uuid.UUID
    text: str  # normalizado
    amount: Decimal
    on: date


@dataclass(frozen=True, slots=True)
class Payment:
    """O que devia aparecer no banco: `amount` com sinal, entre `start` e `end`."""

    key: str
    amount: Decimal
    on: date
    start: date
    end: date


def income_payment(key: str, amount: Decimal, on: date) -> Payment:
    return Payment(key, amount, on, on - _BEFORE, on + _AFTER)


def match(payments: Sequence[Payment], entries: Sequence[BankEntry]) -> dict[str, uuid.UUID]:
    """Pagamento → lançamento, um a um, dos mais perto da data."""
    pairs = sorted(
        (abs((entry.on - pay.on).days), pay.on, pay.key, str(entry.id), entry.id)
        for pay in payments
        for entry in entries
        if entry.amount == pay.amount and pay.start <= entry.on <= pay.end
    )
    found: dict[str, uuid.UUID] = {}
    used: set[uuid.UUID] = set()
    for _, _, key, _, entry_id in pairs:
        if key not in found and entry_id not in used:
            found[key] = entry_id
            used.add(entry_id)
    return found


def match_incomes(
    payments: Sequence[Payment], entries: Sequence[BankEntry]
) -> dict[str, uuid.UUID]:
    """Um a um e, no que sobrar, a soma de tudo o que pagou naquele dia."""
    found = match(payments, entries)
    free = [entry for entry in entries if entry.id not in set(found.values())]
    days: dict[date, list[Payment]] = defaultdict(list)
    for pay in payments:
        if pay.key not in found:
            days[pay.on].append(pay)
    together = {str(day): items for day, items in days.items() if len(items) > 1}
    sums = [
        income_payment(day, sum((p.amount for p in items), Decimal(0)), items[0].on)
        for day, items in together.items()
    ]
    for day, entry_id in match(sums, free).items():
        found.update((pay.key, entry_id) for pay in together[day])
    return found


def is_broker(institution: str, name: str) -> bool:
    """A conta é de corretora: pela instituição ou pelo nome (normalizado)."""
    return institution in _BROKER_HOUSES or to_broker(name)


def to_broker(text: str) -> bool:
    return _BROKER.search(text) is not None
