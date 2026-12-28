"""Qual gasto uma entrada devolve: sugestões para a pessoa confirmar, nunca automático.

Quatro pistas, nesta ordem:

- **estorno:** no mesmo cartão, a loja da compra, até 60 dias depois e sem passar do valor;
- **dividido:** a entrada é o que falta de um gasto dividido (ou uma parte igual dele);
- **costume:** a mesma pessoa já devolveu esse mesmo gasto antes (a internet de todo mês);
- **valor:** é o gasto inteiro, com pequena folga, ou uma parte igual entre 2 e 6 pessoas.

Várias entradas que juntas fecham um gasto também são sugeridas (`suggest_sums`).

E o **troco**: quem deve 79,90 manda 80. A sobra pequena não deixa a entrada por resolver.
"""

import re
import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from itertools import combinations
from typing import Literal

_WORD = re.compile(r"[A-Z0-9]{2,}")
CENT = Decimal("0.01")
MAX_PEOPLE = 6
# Troco: até R$ 5 e até 5% da entrada.
CHANGE_LIMIT = Decimal(5)
CHANGE_SHARE = Decimal("0.05")
# O valor inteiro pode vir arredondado: até R$ 1 e até 2%.
ROUND_LIMIT = Decimal(1)
ROUND_SHARE = Decimal("0.02")
# Dias entre o gasto e a entrada (positivo: o gasto veio antes).
AMOUNT_DAYS = range(-5, 16)
HABIT_DAYS = range(-20, 46)
REFUND_DAYS = range(61)
# O que o banco põe em volta do nome da loja num estorno.
_REFUND_NOISE = frozenset(
    {
        "ESTORNO",
        "DEVOLUCAO",
        "CANCELAMENTO",
        "CANCELADA",
        "CREDITO",
        "REEMBOLSO",
        "COMPRA",
        "PARCELA",
        "DE",
        "DA",
        "DO",
    }
)

type Reason = Literal["refund", "shared", "habit", "amount"]


@dataclass(frozen=True, slots=True)
class Side:
    """Um lado de um reembolso; valores positivos."""

    id: uuid.UUID
    text: str  # normalizado e sem números
    on: date
    left: Decimal  # o que ainda não foi ligado
    missing: Decimal = Decimal(0)  # gasto dividido: o que os outros ainda devem
    card: uuid.UUID | None = None  # o cartão, quando é de um


@dataclass(frozen=True, slots=True)
class Suggestion:
    income_id: uuid.UUID
    expense_id: uuid.UUID
    reason: Reason


def is_change(amount: Decimal, left: Decimal) -> bool:
    """O que sobrou de uma entrada já ligada é só troco?"""
    return left <= min(CHANGE_LIMIT, amount * CHANGE_SHARE)


def _equal_part(amount: Decimal, total: Decimal, start: int) -> bool:
    return any(abs(amount - total / people) <= CENT for people in range(start, MAX_PEOPLE + 1))


def _whole(amount: Decimal, total: Decimal) -> bool:
    return abs(amount - total) <= min(ROUND_LIMIT, total * ROUND_SHARE)


def _is_refund(income: Side, expense: Side, days: int) -> bool:
    if income.card is None or income.card != expense.card or days not in REFUND_DAYS:
        return False
    store = set(_WORD.findall(income.text)) - _REFUND_NOISE
    return bool(store) and income.left <= expense.left and store <= set(_WORD.findall(expense.text))


def reason_for(income: Side, expense: Side, habits: Collection[tuple[str, str]]) -> Reason | None:
    """`habits`: os pares (texto da entrada, texto do gasto) já ligados antes."""
    days = (income.on - expense.on).days
    if _is_refund(income, expense, days):
        return "refund"
    if expense.missing > 0:
        fits = _whole(income.left, expense.missing) or _equal_part(income.left, expense.missing, 2)
        return "shared" if fits else None
    if expense.left <= 0:
        return None
    if (
        (income.text, expense.text) in habits
        and days in HABIT_DAYS
        and (income.left <= expense.left or is_change(income.left, income.left - expense.left))
    ):
        return "habit"
    if days in AMOUNT_DAYS and (
        _whole(income.left, expense.left) or _equal_part(income.left, expense.left, 2)
    ):
        return "amount"
    return None


_ORDER: dict[Reason, int] = {"refund": 0, "shared": 1, "habit": 2, "amount": 3}


def distance(income_on: date, expense_on: date) -> tuple[int, bool]:
    """Perto primeiro; no empate, o gasto que veio antes da entrada."""
    days = (income_on - expense_on).days
    return abs(days), days < 0


def suggest(
    incomes: Sequence[Side], expenses: Sequence[Side], habits: Collection[tuple[str, str]]
) -> list[Suggestion]:
    """No máximo uma por entrada. O que uma sugestão usa do gasto não serve para a outra."""
    open_ones = {e.id: e for e in expenses}
    found = []
    for income in incomes:
        options = [
            (_ORDER[reason], distance(income.on, expense.on), str(expense.id), reason, expense)
            for expense in open_ones.values()
            if (reason := reason_for(income, expense, habits)) is not None
        ]
        if not options:
            continue
        *_, reason, chosen = min(options, key=lambda o: o[:3])
        found.append(Suggestion(income.id, chosen.id, reason))
        # Só o que falta do dividido diminui; no resto, a parte igual vale sobre o total.
        used = max(chosen.missing - income.left, Decimal(0))
        if chosen.missing > 0:
            if used > 0:
                open_ones[chosen.id] = replace(chosen, missing=used)
            else:
                del open_ones[chosen.id]
        elif _whole(income.left, chosen.left) or income.left > chosen.left:
            del open_ones[chosen.id]
    return found


@dataclass(frozen=True, slots=True)
class SumSuggestion:
    """Várias entradas que, juntas, fecham um gasto ao centavo."""

    expense_id: uuid.UUID
    income_ids: tuple[uuid.UUID, ...]


MAX_IN_SUM = 3
# Com muitas entradas soltas, alguma soma bate por acaso.
MAX_NEAR = 20


def suggest_sums(incomes: Sequence[Side], expenses: Sequence[Side]) -> list[SumSuggestion]:
    """Duas ou três entradas perto do gasto que somam o que falta dele. Só quando há um jeito
    só: com dois possíveis, seria chute. Cada entrada entra em uma soma no máximo."""
    free = {income.id: income for income in incomes}
    found = []
    for expense in sorted(expenses, key=lambda e: (e.missing <= 0, e.on, str(e.id))):
        target = expense.missing if expense.missing > 0 else expense.left
        near = [
            income
            for income in free.values()
            if 0 < income.left < target and (income.on - expense.on).days in AMOUNT_DAYS
        ]
        if len(near) > MAX_NEAR:
            continue
        for size in range(2, MAX_IN_SUM + 1):
            fits = [c for c in combinations(near, size) if sum(i.left for i in c) == target]
            if fits:
                if len(fits) == 1:
                    ids = tuple(income.id for income in fits[0])
                    found.append(SumSuggestion(expense.id, ids))
                    for key in ids:
                        del free[key]
                break
    return found
