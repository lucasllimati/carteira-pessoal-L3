"""Tendências dos gastos (Finanças, ideias B6, C4 e C6), pelos totais de cada dia, em reais.

- **Estilo de vida (B6):** receita e gasto médios dos últimos meses fechados contra os mesmos
  meses do ano anterior (13º com 13º). Usa até 12 meses seguidos com movimento nos dois anos;
  com menos de 3, não há leitura. "Mudou" é a partir de 5%.
- **Ano contra ano (C6):** o mês e o ano até aqui contra o mesmo período do ano anterior, por
  categoria. Período em curso para no mesmo dia nos dois anos.
- **Ritmo (C4):** gasto médio por dia da semana e por dia do mês, em até 12 meses fechados,
  desde o primeiro com gasto (pelo menos 3).
"""

import calendar
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import CategoryKind

MAX_MONTHS = 12
MIN_MONTHS = 3
CHANGED = Decimal("0.05")  # variação a partir da qual a receita ou o gasto "mudou"
ABSORBED = Decimal("0.5")  # parte do aumento da receita que virou gasto
_YEAR = 12
_CENTS = Decimal("0.01")
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class DayTotal:
    """Soma de um dia numa categoria: receita, o que entrou; gasto, o que saiu sem o estorno."""

    day: date
    kind: CategoryKind
    category_id: uuid.UUID | None
    amount: Decimal


class Lifestyle(StrEnum):
    ABSORBED = "absorbed"  # a receita subiu e pelo menos metade do aumento virou gasto
    SAVED = "saved"  # a receita subiu e a maior parte do aumento ficou
    SPENDING_UP = "spending_up"  # o gasto subiu sem a receita subir
    INCOME_DOWN = "income_down"  # a receita caiu, com o gasto que for
    SPENDING_DOWN = "spending_down"  # o gasto caiu com a receita parecida
    STEADY = "steady"


@dataclass(frozen=True, slots=True)
class LifestyleTrend:
    months: int
    first: YearMonth
    last: YearMonth
    income_before: Decimal  # médias por mês
    income_now: Decimal
    expense_before: Decimal
    expense_now: Decimal
    verdict: Lifestyle


@dataclass(frozen=True, slots=True)
class Period:
    start: date
    end: date


@dataclass(frozen=True, slots=True)
class CategoryChange:
    kind: CategoryKind
    category_id: uuid.UUID | None
    now: Decimal
    before: Decimal


@dataclass(frozen=True, slots=True)
class Comparison:
    now: Period
    before: Period
    rows: list[CategoryChange]  # da maior diferença para a menor


@dataclass(frozen=True, slots=True)
class Rhythm:
    months: int
    weekdays: list[Decimal]  # média por segunda, terça… domingo
    days: list[Decimal]  # média no dia 1, 2… 31


def last_closed(month: YearMonth, today: date) -> YearMonth:
    """O último mês fechado antes de `month` (o mês em curso nunca conta)."""
    return min(month, YearMonth.from_date(today)).shift(-1)


def window_start(month: YearMonth, today: date) -> date:
    """O primeiro dia de que as três leituras precisam."""
    return min(
        last_closed(month, today).shift(1 - 2 * _YEAR), YearMonth(month.year - 1, 1)
    ).first_day()


def _verdict(
    income_before: Decimal, income_now: Decimal, expense_before: Decimal, expense_now: Decimal
) -> Lifestyle:
    raised = income_now - income_before
    spent = expense_now - expense_before
    if raised > 0 and raised >= income_before * CHANGED:
        return Lifestyle.ABSORBED if spent >= raised * ABSORBED else Lifestyle.SAVED
    if raised < 0 and -raised >= income_before * CHANGED:
        return Lifestyle.INCOME_DOWN
    if spent != 0 and abs(spent) >= expense_before * CHANGED:
        return Lifestyle.SPENDING_UP if spent > 0 else Lifestyle.SPENDING_DOWN
    return Lifestyle.STEADY


def lifestyle(totals: Iterable[DayTotal], last: YearMonth) -> LifestyleTrend | None:
    flows: dict[YearMonth, dict[CategoryKind, Decimal]] = {}
    for item in totals:
        month = flows.setdefault(YearMonth.from_date(item.day), {})
        month[item.kind] = month.get(item.kind, _ZERO) + item.amount
    size = 0
    while size < MAX_MONTHS and all(last.shift(-size - back) in flows for back in (0, _YEAR)):
        size += 1
    if size < MIN_MONTHS:
        return None

    def average(kind: CategoryKind, back: int) -> Decimal:
        found = (flows[last.shift(-i - back)].get(kind, _ZERO) for i in range(size))
        return (sum(found, _ZERO) / size).quantize(_CENTS)

    income = average(CategoryKind.INCOME, _YEAR), average(CategoryKind.INCOME, 0)
    expense = average(CategoryKind.EXPENSE, _YEAR), average(CategoryKind.EXPENSE, 0)
    return LifestyleTrend(
        size, last.shift(1 - size), last, *income, *expense, _verdict(*income, *expense)
    )


def _year_before(period: Period) -> Period:
    end = YearMonth.from_date(period.end)
    before = end.shift(-_YEAR)
    whole = period.end == end.last_day()
    day = before.last_day().day if whole else min(period.end.day, before.last_day().day)
    return Period(
        period.start.replace(year=period.start.year - 1), date(before.year, before.month, day)
    )


def compare(totals: Sequence[DayTotal], start: date, month: YearMonth, today: date) -> Comparison:
    """De `start` (dia 1) ao fim de `month`, ou até hoje se ele é o mês em curso."""
    end = today if YearMonth.from_date(today) == month else month.last_day()
    now = Period(start, end)
    before = _year_before(now)
    sums: dict[tuple[CategoryKind, uuid.UUID | None], list[Decimal]] = {}
    for item in totals:
        for index, period in enumerate((now, before)):
            if period.start <= item.day <= period.end:
                sums.setdefault((item.kind, item.category_id), [_ZERO, _ZERO])[index] += item.amount
    rows = [CategoryChange(kind, category, *pair) for (kind, category), pair in sums.items()]
    rows.sort(key=lambda r: (-abs(r.now - r.before), r.kind.value, str(r.category_id)))
    return Comparison(now, before, rows)


def rhythm(totals: Iterable[DayTotal], last: YearMonth) -> Rhythm | None:
    first_allowed = last.shift(1 - MAX_MONTHS).first_day()
    spent: dict[date, Decimal] = {}
    for item in totals:
        if item.kind is CategoryKind.EXPENSE and first_allowed <= item.day <= last.last_day():
            spent[item.day] = spent.get(item.day, _ZERO) + item.amount
    if not spent:
        return None
    start = YearMonth.from_date(min(spent)).first_day()
    months = (last.year - start.year) * _YEAR + last.month - start.month + 1
    if months < MIN_MONTHS:
        return None
    weekdays = [[_ZERO, _ZERO] for _ in calendar.day_name]
    days = [[_ZERO, _ZERO] for _ in range(31)]
    for offset in range((last.last_day() - start).days + 1):
        day = start + timedelta(days=offset)
        for slot in (weekdays[day.weekday()], days[day.day - 1]):
            slot[0] += spent.get(day, _ZERO)
            slot[1] += 1

    def average(slot: list[Decimal]) -> Decimal:
        return max(slot[0] / slot[1], _ZERO).quantize(_CENTS)

    return Rhythm(months, [average(s) for s in weekdays], [average(s) for s in days])
