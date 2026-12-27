"""Por que o saldo do app não bate com o do banco: as causas prováveis, da mais certa para a
menos certa. Só aponta; quem corrige é a pessoa.

`difference` = saldo no app menos saldo no banco. Positiva: no app há dinheiro a mais (falta
uma saída ou sobra uma entrada). Uma causa **explica** quando, sozinha, zera a diferença.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum
from itertools import pairwise

NEAR = timedelta(days=3)  # o banco lança um pouco antes ou depois do dia digitado
QUIET = timedelta(days=10)  # menos que isso é só uma semana sem gastar
MAX_CAUSES = 6
_MAX_GAPS = 2


class CauseKind(StrEnum):
    DUPLICATE = "duplicate"  # o mesmo dinheiro duas vezes
    WRONG_SIGN = "wrong_sign"  # digitado como entrada, mas era saída (ou o contrário)
    ONLY_BY_HAND = "only_by_hand"  # digitado, e o banco não tem
    OTHER_SIDE = "other_side"  # transferência que só apareceu na outra conta
    GAP = "gap"  # dias sem nenhum lançamento: pode faltar extrato
    OPENING = "opening"  # o saldo inicial nunca foi conferido


@dataclass(frozen=True, slots=True)
class Entry:
    id: uuid.UUID
    posted_on: date
    amount: Decimal
    by_hand: bool


@dataclass(frozen=True, slots=True)
class Cause:
    kind: CauseKind
    explains: bool
    entries: tuple[uuid.UUID, ...] = ()
    start: date | None = None  # só no período sem lançamentos
    end: date | None = None


def _duplicates(entries: Sequence[Entry], difference: Decimal) -> list[Cause]:
    """Mesmo valor em até 3 dias. Dois do extrato só contam se explicam a diferença: duas
    passagens iguais no mesmo dia são comuns."""
    same: dict[Decimal, list[Entry]] = defaultdict(list)
    for entry in entries:
        same[entry.amount].append(entry)
    found: list[Cause] = []
    for amount, group in same.items():
        used: set[uuid.UUID] = set()
        ordered = sorted(group, key=lambda e: (e.posted_on, str(e.id)))
        for first, second in pairwise(ordered):
            if first.id in used or second.posted_on - first.posted_on > NEAR:
                continue
            if first.by_hand == second.by_hand and amount != difference:
                continue
            used |= {first.id, second.id}
            found.append(
                Cause(
                    CauseKind.DUPLICATE,
                    explains=amount == difference,
                    entries=(first.id, second.id),
                )
            )
    return found


def _gaps(days: Iterable[date], start: date, end: date) -> list[Cause]:
    marks = [start - timedelta(days=1), *sorted(set(days)), end + timedelta(days=1)]
    quiet = [
        (after - before, before + timedelta(days=1), after - timedelta(days=1))
        for before, after in pairwise(marks)
        if after - before > QUIET
    ]
    quiet.sort(key=lambda gap: (-gap[0], gap[1]))
    return [Cause(CauseKind.GAP, explains=False, start=a, end=b) for _, a, b in quiet[:_MAX_GAPS]]


def causes(
    difference: Decimal,
    entries: Sequence[Entry],
    elsewhere: Sequence[Entry],
    *,
    start: date,
    end: date,
    imported: bool,
    opening_checked: bool,
) -> list[Cause]:
    """`entries`: os da conta entre `start` (o dia depois da última conferência certa, ou o do
    saldo inicial) e `end`; `elsewhere`: os das outras contas, na mesma moeda e fora de
    transferência. `imported`: a conta recebe extrato, então dias vazios dizem algo."""
    if difference == 0:
        return []
    found = _duplicates(entries, difference)
    paired = {key for cause in found for key in cause.entries}
    for entry in entries:
        if not entry.by_hand or entry.id in paired:
            continue
        if entry.amount * 2 == difference:
            found.append(Cause(CauseKind.WRONG_SIGN, explains=True, entries=(entry.id,)))
        elif entry.amount == difference:
            found.append(Cause(CauseKind.ONLY_BY_HAND, explains=True, entries=(entry.id,)))
    found += [
        Cause(CauseKind.OTHER_SIDE, explains=True, entries=(entry.id,))
        for entry in elsewhere
        if entry.amount == difference
    ]
    if imported:
        found += _gaps((entry.posted_on for entry in entries), start, end)
    found.sort(key=lambda cause: not cause.explains)  # estável: mantém a ordem dos tipos
    found = found[: MAX_CAUSES - (not opening_checked)]
    if not opening_checked:
        found.append(Cause(CauseKind.OPENING, explains=False))
    return found
