"""Cobranças para conferir (Finanças, ideia B4), pelo histórico. Só avisa, nada é gravado.

- **Ficou mais caro:** uma cobrança por vez, a intervalos iguais (1, 2 ou 3 meses, com pelo
  menos 3 cobranças antes; ou 12 meses, com uma), de preço estável (até 10% de diferença), cuja
  última veio pelo menos 5% e R$ 1,00 acima da média das anteriores. Conta que sempre varia
  (luz, água) fica de fora, e o aviso some na cobrança seguinte ou se a última foi estornada.
- **Veio repetida:** o que nas duas vezes anteriores veio uma vez só e, neste mês ou no passado,
  veio duas ou mais com o mesmo valor. Estorno do mesmo valor no mês desconta.
- **Juros, tarifas e IOF do ano:** pelo texto do lançamento, já com os estornos abatidos, e os
  que mais pesaram.
"""

import re
import uuid
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.rules import suggest_pattern
from carteira.domain.finance.suggestions import (
    MAX_SUGGESTIONS,
    MIN_PATTERN,
    Seen,
    month_index,
    steady_interval,
)

MIN_RISE = Decimal("0.05")
MIN_RISE_AMOUNT = Decimal(1)
STABLE = Decimal("0.10")
_BEFORE = 3  # cobranças anteriores que formam o preço de costume
_YEARLY = 2  # a deste ano e a do ano passado
_CENTS = Decimal("0.01")
_IOF = re.compile(r"\bIOF\b")
# "ANUIDADE" sozinha pode ser a de um conselho profissional; "CESTA", a de supermercado.
_FEE = re.compile(r"\bTARIFAS?\b|\bTAR\b|\bCESTA (DE )?SERV|\bANUIDADE (DIFERENCIADA|.*\bCARTAO)\b")
# Os juros que a pessoa recebe (JCP, rendimento) entram positivos e não contam.
_INTEREST = re.compile(
    r"\bJUROS\b|\bENCARGOS?\b|\bROTATIVO\b|\bMORA\b|\bMULTA (POR |DE |DO )?(ATRASO|FATURA|MORA)"
    r"|\bCHEQUE ESPECIAL\b"
)
_NOT_INTEREST = re.compile(r"\bCAPITAL\b|\bJCP\b|\bSEM JUROS\b")
_REFUND = re.compile(r"\bESTORNO|\bDEVOL|\bCANCEL|\bREEMBOLSO")
_TOP = 5


@dataclass(frozen=True, slots=True)
class PriceRise:
    pattern: str
    category_id: uuid.UUID | None
    usual: Decimal  # média das anteriores, positiva
    amount: Decimal  # a última, positiva
    every: int
    month: YearMonth


@dataclass(frozen=True, slots=True)
class RepeatedCharge:
    pattern: str
    category_id: uuid.UUID | None
    amount: Decimal  # de cada uma, positiva
    count: int  # quantas ficaram, sem as estornadas
    month: YearMonth
    days: list[int]  # de todas, com as estornadas (não dá para saber qual foi)
    refunded: int


@dataclass(frozen=True, slots=True)
class YearFees:
    year: int
    fees: Decimal
    iof: Decimal
    count: int  # lançamentos somados, com os estornos
    interest: Decimal = Decimal(0)  # juros, multa e encargos de atraso
    top: tuple[tuple[str, Decimal], ...] = ()  # os textos que mais pesaram


def _by_pattern(entries: Iterable[Seen]) -> dict[str, dict[YearMonth, list[Seen]]]:
    groups: dict[str, dict[YearMonth, list[Seen]]] = {}
    for item in entries:
        pattern = suggest_pattern(item.text)
        if len(pattern) >= MIN_PATTERN:
            groups.setdefault(pattern, {}).setdefault(item.month, []).append(item)
    return groups


def _charges(months: dict[YearMonth, list[Seen]]) -> dict[YearMonth, list[Seen]]:
    """Só as saídas, nos meses em que houve alguma."""
    found = {m: [i for i in items if i.amount < 0] for m, items in months.items()}
    return {m: items for m, items in found.items() if items}


def _rise(pattern: str, seen: dict[YearMonth, list[Seen]], today: YearMonth) -> PriceRise | None:
    charges = _charges(seen)
    months = sorted(charges)
    for size in (_BEFORE + 1, _YEARLY):
        window = months[-size:]
        every = steady_interval(window) if len(window) == size else None
        if every is not None:
            break
    else:
        return None
    if month_index(today) - month_index(window[-1]) > every:
        return None
    if any(len(charges[m]) != 1 for m in window):
        return None
    *before, last = (-charges[m][0].amount for m in window)
    if max(before) - min(before) > min(before) * STABLE:
        return None
    usual = (sum(before, Decimal(0)) / len(before)).quantize(_CENTS)
    refunded = any(i.amount == last for i in seen[window[-1]])  # por inteiro, no mês
    if refunded or last - usual < max(usual * MIN_RISE, MIN_RISE_AMOUNT):
        return None
    return PriceRise(pattern, charges[window[-1]][0].category_id, usual, last, every, window[-1])


def price_rises(entries: Iterable[Seen], today: YearMonth) -> list[PriceRise]:
    """As que mais subiram em reais primeiro."""
    found = [
        rise
        for pattern, months in _by_pattern(entries).items()
        if (rise := _rise(pattern, months, today)) is not None
    ]
    found.sort(key=lambda r: (r.usual - r.amount, r.pattern))
    return found[:MAX_SUGGESTIONS]


def _repeats(
    pattern: str, months: dict[YearMonth, list[Seen]], month: YearMonth
) -> Iterable[RepeatedCharge]:
    charges = _charges(months)
    before = sorted(m for m in charges if m < month)[-2:]
    if month not in charges or steady_interval([*before, month]) is None:
        return
    if any(len(charges[m]) != 1 for m in before):
        return
    refunds = Counter(i.amount for i in months[month] if i.amount > 0)
    for amount, times in Counter(-i.amount for i in charges[month]).items():
        left = times - refunds[amount]
        if left > 1:
            same = [i for i in charges[month] if -i.amount == amount]
            days = sorted(i.day for i in same)
            yield RepeatedCharge(
                pattern, same[0].category_id, amount, left, month, days, times - left
            )


def repeated_charges(entries: Iterable[Seen], today: YearMonth) -> list[RepeatedCharge]:
    """Deste mês e do passado, da mais recente e mais cara para a menos."""
    found = [
        item
        for pattern, months in _by_pattern(entries).items()
        for month in (today, today.shift(-1))
        for item in _repeats(pattern, months, month)
    ]
    found.sort(key=lambda r: (-month_index(r.month), -r.amount, r.pattern))
    return found[:MAX_SUGGESTIONS]


def year_fees(entries: Iterable[Seen], year: int) -> YearFees:
    fees = iof = interest = Decimal(0)
    count = 0
    by_text: dict[str, Decimal] = {}
    for item in entries:
        if item.month.year != year:
            continue
        if _IOF.search(item.text):
            iof -= item.amount
        elif _FEE.search(item.text):
            fees -= item.amount
        elif _is_interest(item):
            interest -= item.amount
        else:
            continue
        count += 1
        name = suggest_pattern(item.text) or item.text
        by_text[name] = by_text.get(name, Decimal(0)) - item.amount
    top = sorted((pair for pair in by_text.items() if pair[1] > 0), key=lambda p: (-p[1], p[0]))
    return YearFees(year, fees, iof, count, interest, tuple(top[:_TOP]))


def _is_interest(item: Seen) -> bool:
    if not _INTEREST.search(item.text) or _NOT_INTEREST.search(item.text):
        return False
    return item.amount < 0 or _REFUND.search(item.text) is not None
