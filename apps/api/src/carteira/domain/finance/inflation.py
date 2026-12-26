"""Inflação pessoal (ideia B5): quanto o gasto por mês mudou em um ano, contra o IPCA.

Compara os últimos 12 meses com os 12 anteriores, no total e por categoria. O IPCA sai na
mesma conta: a média do índice de preços nos 12 meses contra a média dos 12 anteriores. Por
isso ele difere do "IPCA de 12 meses" das notícias, que compara só as duas pontas.

É a mudança do **gasto**, não do preço: comprar mais também aumenta.
"""

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from carteira.domain.calendar import YearMonth
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

WINDOW = 12
_HUNDRED = Decimal(100)


@dataclass(frozen=True, slots=True)
class SpendingChange[K: Hashable]:
    key: K
    before: Decimal
    now: Decimal
    pct: Decimal | None  # None = sem gasto no ano anterior


def change_pct(before: Decimal, now: Decimal) -> Decimal | None:
    if before <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (now / before - 1) * _HUNDRED


def spending_changes[K: Hashable](
    table: Mapping[K, Sequence[Decimal]],
) -> list[SpendingChange[K]]:
    """`table`: 24 meses por categoria, do mais antigo ao mais novo. A maior diferença em
    dinheiro vem primeiro. Estorno maior que o gasto do ano conta como nada."""
    found = []
    for key, values in table.items():
        if len(values) != 2 * WINDOW:
            raise ValueError("need 24 months")
        before = max(sum(values[:WINDOW], Decimal(0)), Decimal(0))
        now = max(sum(values[WINDOW:], Decimal(0)), Decimal(0))
        if before or now:
            found.append(SpendingChange(key, before, now, change_pct(before, now)))
    return sorted(found, key=lambda c: (-abs(c.now - c.before), str(c.key)))


def at_prices_of(
    amounts: Mapping[YearMonth, Decimal], monthly: Mapping[YearMonth, Decimal], last: YearMonth
) -> Decimal | None:
    """A soma de `amounts` com cada mês corrigido pelo IPCA até `last`; `None` se faltar mês."""
    total = Decimal(0)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for month, amount in amounts.items():
            factor = Decimal(1)
            step = month.next()
            while step <= last:
                if step not in monthly:
                    return None
                factor *= 1 + monthly[step] / _HUNDRED
                step = step.next()
            total += amount * factor
    return total


def official_change(monthly: Mapping[YearMonth, Decimal], first: YearMonth) -> Decimal | None:
    """A mesma conta com o IPCA mensal (%): índice médio dos 12 meses a partir de `first` contra
    o dos 12 anteriores. `None` se faltar algum mês."""
    months = [first.shift(offset) for offset in range(-WINDOW, WINDOW)]
    if any(month not in monthly for month in months):
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        level = Decimal(1)
        levels = []
        for month in months:
            level *= 1 + monthly[month] / _HUNDRED
            levels.append(level)
        return change_pct(sum(levels[:WINDOW], Decimal(0)), sum(levels[WINDOW:], Decimal(0)))
