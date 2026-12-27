"""O gasto acumulado do mês, dia a dia, contra o normal (a média dos meses fechados)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.calendar import YearMonth
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

MONTHS = 6  # meses fechados que formam o normal
MIN_MONTHS = 2  # com menos, não há normal
_CENT = Decimal("0.01")
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PaceDay:
    day: date
    spent: Decimal | None  # nulo depois de hoje
    normal: Decimal | None  # nulo sem meses que cheguem


@dataclass(frozen=True, slots=True)
class Pace:
    months: int  # quantos meses fechados entraram no normal
    days: list[PaceDay]


def _running(spent: dict[date, Decimal], month: YearMonth, size: int) -> list[Decimal]:
    """O acumulado em cada dia de 1 a `size`; num mês mais curto, o último dia se repete."""
    total, found = _ZERO, []
    for number in range(1, size + 1):
        if number <= month.last_day().day:
            total += spent.get(date(month.year, month.month, number), _ZERO)
        found.append(total)
    return found


def pace(
    spent: Iterable[tuple[date, Decimal]],
    month: YearMonth,
    before: Sequence[YearMonth],
    today: date,
) -> Pace:
    """`spent`: o gasto de cada dia (estorno abate). Só os meses de `before` com algum gasto
    contam no normal: conta nova não parece gastar menos."""
    days: dict[date, Decimal] = {}
    for day, amount in spent:
        days[day] = days.get(day, _ZERO) + amount
    size = month.last_day().day
    known = {YearMonth.from_date(day) for day, amount in days.items() if amount > 0}
    past = [_running(days, m, size) for m in before if m in known]
    current = _running(days, month, size)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        normal = (
            [(sum(column, _ZERO) / len(past)).quantize(_CENT) for column in zip(*past, strict=True)]
            if len(past) >= MIN_MONTHS
            else None
        )
    found = []
    for index in range(size):
        day = date(month.year, month.month, index + 1)
        found.append(
            PaceDay(
                day, current[index] if day <= today else None, normal[index] if normal else None
            )
        )
    return Pace(len(past) if normal else 0, found)
