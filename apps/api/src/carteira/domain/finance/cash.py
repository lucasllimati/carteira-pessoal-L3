"""O dinheiro da conta nos próximos dias, só com o que já tem dia e valor marcados.

O que outras pessoas devem nunca entra: quem conta com esse dinheiro fica sem. O gasto do dia a
dia também não entra, e a tela diz isso.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

type DueKind = Literal["recurring", "invoice", "entry"]


@dataclass(frozen=True, slots=True)
class Due:
    on: date
    amount: Decimal  # saída negativa
    name: str
    kind: DueKind


@dataclass(frozen=True, slots=True)
class CashDay:
    day: date
    balance: Decimal  # no fim do dia
    items: tuple[Due, ...]


@dataclass(frozen=True, slots=True)
class CashAhead:
    start: Decimal
    days: list[CashDay]
    short_on: date | None  # o primeiro dia abaixo de zero
    missing: Decimal  # quanto falta no pior dia


def cash_ahead(start: Decimal, dues: Iterable[Due], first: date, last: date) -> CashAhead:
    """Dia a dia, de `first` a `last`. A ordem dentro do dia não é conhecida: vale o saldo do
    fim dele."""
    by_day: dict[date, list[Due]] = defaultdict(list)
    for due in dues:
        if first <= due.on <= last:
            by_day[due.on].append(due)
    balance, day, days = start, first, []
    while day <= last:
        items = sorted(by_day[day], key=lambda d: (d.amount, d.name))
        balance += sum((d.amount for d in items), Decimal(0))
        days.append(CashDay(day, balance, tuple(items)))
        day += timedelta(days=1)
    short_on = next((d.day for d in days if d.balance < 0), None)
    lowest = min((d.balance for d in days), default=start)
    return CashAhead(start, days, short_on, max(-lowest, Decimal(0)))
