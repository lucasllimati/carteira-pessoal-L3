"""Número mágico: quantas unidades de um ativo é preciso ter para o rendimento comprar mais uma.

Número mágico = ⌈preço ÷ rendimento por unidade⌉.

O rendimento por unidade tem três bases, todas só com proventos recorrentes (dividendos,
JCP e rendimentos) já pagos:

- média do ano (a padrão): o que foi pago desde 1º de janeiro ÷ número do mês atual;
- média de 12 meses: o que foi pago nos últimos 12 meses ÷ 12;
- último pagamento: o que foi pago na data de pagamento mais recente (se foi nos
  últimos 12 meses; quem parou de pagar não tem número).

Nível: quantas vezes a pessoa já tem o número mágico, ou seja, quantas unidades por período
o rendimento compra. A escada sobe de um em um até 10 e depois por números redondos (15, 20,
25, 50, 100 e de 50 em 50); o "marco redondo" pula de 5 para 10.

A soma e o divisor andam separados (`IncomeBase`) para a divisão ser feita uma vez só:
1,00 por unidade em 12 meses e preço de 1,00 dá 12, e não 13 por causa de uma dízima.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal, localcontext

from carteira.domain.income import RECURRING_INCOME, IncomeEvent
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.metrics import dividends_per_share, rolling_year_start

# Acima disso o número não ajuda ninguém (rendimento irrisório perto do preço).
MAX_MAGIC = 10**12
_NOISE = Decimal("1E-12")  # resto de dízima na 13ª casa não vira uma unidade a mais
_MONTHS = 12


# Degraus depois de 10; acima de 100, de 50 em 50.
_ROUND_STEPS = (10, 15, 20, 25, 50, 100)
_STEP_AFTER_100 = 50
_ONE_BY_ONE_UNTIL = 10
_ROUND_ONE_BY_ONE_UNTIL = 5


def magic_level(quantity: Decimal, magic: int) -> int:
    """⌊quantidade ÷ número mágico⌋: quantas unidades por período o rendimento já compra."""
    if magic <= 0 or quantity <= 0:
        return 0
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return int((quantity / magic).to_integral_value(rounding=ROUND_FLOOR))


def next_level(level: int) -> int:
    """Próximo degrau: 1, 2, …, 10, depois 15, 20, 25, 50, 100, 150, 200…"""
    return _next(level, _ONE_BY_ONE_UNTIL)


def next_round_level(level: int) -> int:
    """Próximo marco redondo: 1, 2, 3, 4, 5, 10, 15, 20, 25, 50, 100, 150…"""
    return _next(level, _ROUND_ONE_BY_ONE_UNTIL)


def _next(level: int, one_by_one_until: int) -> int:
    if level < 0:
        raise ValueError(f"nível negativo: {level}")
    if level < one_by_one_until:
        return level + 1
    for step in _ROUND_STEPS:
        if step > level:
            return step
    return (level // _STEP_AFTER_100 + 1) * _STEP_AFTER_100


@dataclass(frozen=True, slots=True)
class IncomeBase:
    """Rendimento por unidade: `total` pago, repartido em `periods` períodos."""

    total: Decimal
    periods: int

    @property
    def per_period(self) -> Decimal:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.total / self.periods


@dataclass(frozen=True, slots=True)
class IncomeBases:
    year_average: IncomeBase | None
    twelve_months: IncomeBase | None
    last_payment: IncomeBase | None
    last_paid_on: date | None
    months_paid: int  # meses do ano atual com algum pagamento


@dataclass(frozen=True, slots=True)
class MonthIncome:
    month: date  # dia 1º
    per_unit: Decimal  # pago nesse mês
    average: IncomeBase | None  # média do ano até o fim desse mês


def magic_number(price: Decimal, income: Decimal, periods: int = 1) -> int | None:
    """⌈preço ÷ (rendimento ÷ períodos)⌉; sem preço ou rendimento positivo, não há número."""
    if price <= 0 or income <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        ratio = price * periods / income
        if ratio > MAX_MAGIC:
            return None
        settled = ratio.quantize(_NOISE, rounding=ROUND_HALF_EVEN)
        # Preço irrisório perto do rendimento: ainda é preciso ter uma unidade.
        return max(1, int(settled.to_integral_value(rounding=ROUND_CEILING)))


def income_bases(
    events: Iterable[IncomeEvent], *, today: date, quantity_now: Decimal
) -> IncomeBases:
    paid = _recurring_paid(events, today)

    def base(since: date, periods: int) -> IncomeBase | None:
        total = dividends_per_share(paid, since=since, until=today, quantity_now=quantity_now)
        return None if total is None or total <= 0 else IncomeBase(total, periods)

    year_start = date(today.year, 1, 1)
    window = rolling_year_start(today)
    last_paid_on = max((e.pay_date for e in paid if e.pay_date >= window), default=None)
    last = None if last_paid_on is None else base(last_paid_on, 1)
    return IncomeBases(
        year_average=base(year_start, today.month),
        twelve_months=base(window, _MONTHS),
        last_payment=last,
        last_paid_on=None if last is None else last_paid_on,
        months_paid=len({e.pay_date.month for e in paid if e.pay_date >= year_start}),
    )


def monthly_income(
    events: Iterable[IncomeEvent], *, today: date, quantity_now: Decimal
) -> list[MonthIncome]:
    """De janeiro ao mês atual: o pago por unidade em cada mês e a média do ano até ele."""
    paid = _recurring_paid(events, today)
    result: list[MonthIncome] = []
    running = Decimal(0)
    for number in range(1, today.month + 1):
        first = date(today.year, number, 1)
        per_unit = dividends_per_share(
            paid, since=first, until=month_end(first, today), quantity_now=quantity_now
        )
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            running += per_unit or Decimal(0)
        average = IncomeBase(running, number) if running > 0 else None
        result.append(MonthIncome(first, per_unit or Decimal(0), average))
    return result


def month_end(first: date, today: date) -> date:
    """Último dia do mês que começa em `first`, sem passar de hoje."""
    following = date(first.year + first.month // _MONTHS, first.month % _MONTHS + 1, 1)
    return min(following - timedelta(days=1), today)


def _recurring_paid(events: Iterable[IncomeEvent], today: date) -> list[IncomeEvent]:
    return [e for e in events if e.kind in RECURRING_INCOME and e.pay_date <= today]
