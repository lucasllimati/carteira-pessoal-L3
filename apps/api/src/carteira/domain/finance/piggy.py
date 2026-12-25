"""Cofrinho dos gastos do ano (ideia B3): quanto guardar por mês para cada gasto que vem.

- Vale para o gasto que não é de todo mês: a cada 2 meses ou mais, ou só uma vez.
- **Por mês** = o que falta guardar dividido pelos meses até o do gasto, contando o mês em
  curso e não o do gasto (o dinheiro precisa estar lá quando a conta chega). No próprio mês
  do gasto, falta tudo de uma vez. Arredonda para cima: a soma nunca fica centavos abaixo.
- **Guardado** é o que a pessoa informou, e vale só para a ocorrência a que se refere: pago o
  IPVA deste ano, o cofrinho do próximo começa do zero.
"""

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from carteira.domain.calendar import YearMonth

_CENT = Decimal("0.01")
MONTHLY = 1


@dataclass(frozen=True, slots=True)
class PiggyBank:
    due: YearMonth
    months_left: int  # quantos meses ainda dá para guardar, contando este (no mínimo 1)
    saved: Decimal
    missing: Decimal
    per_month: Decimal


def needs_piggy_bank(every: int | None) -> bool:
    return every != MONTHLY


def piggy_bank(
    amount: Decimal, saved: Decimal, *, saved_for: YearMonth | None, due: YearMonth, now: YearMonth
) -> PiggyBank:
    if due < now:
        raise ValueError("due before now")
    kept = saved if saved_for == due else Decimal(0)
    missing = max(amount - kept, Decimal(0))
    distance = (due.year - now.year) * 12 + due.month - now.month
    months = max(distance, 1)
    per_month = (missing / months).quantize(_CENT, rounding=ROUND_CEILING)
    return PiggyBank(due, months, kept, missing, per_month)
