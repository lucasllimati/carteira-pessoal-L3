"""O que a pessoa digitou antes de o extrato ou a fatura chegar (importação de Finanças).

- **Compra comum:** a linha é a mesma compra com o mesmo valor, a até 3 dias dela.
- **Parcela:** a linha tem o mesmo número e total ("2/10"), com valor até 2% diferente (os
  centavos da divisão) e a até 40 dias: a fatura traz a data da compra ou a do mês.
- **De outro arquivo** (a planilha da pessoa e o OFX do banco): só no mesmo dia, ou dois
  gastos iguais em dias seguidos virariam um.
- **Parcela seguinte:** a fatura começou pela 2ª e a digitada é a 1ª da mesma compra. Não é
  duplicata, mas as duas precisam do mesmo texto para a projeção não contar em dobro.

Cada linha e cada digitado entram num par só, os mais próximos primeiro.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.domain.finance.cards import add_months

SAME_DAYS = 3
INSTALLMENT_DAYS = 40
_CENTS = Decimal("0.02")


@dataclass(frozen=True, slots=True)
class Entry:
    day: date
    amount: Decimal
    installment: tuple[int, int] | None = None  # (número, total)
    # Veio de outro arquivo do banco: a data já é a certa, então só vale o mesmo dia.
    exact_day: bool = False


def _close(a: Decimal, b: Decimal) -> bool:
    return (a > 0) == (b > 0) and abs(a - b) <= abs(b) * _CENTS


def _pairs(found: Iterable[tuple[Decimal, int, int, int]]) -> dict[int, int]:
    """Os pares (linha → digitado), do mais próximo ao mais distante."""
    chosen: dict[int, int] = {}
    used: set[int] = set()
    for _, _, line, typed in sorted(found):
        if line not in chosen and typed not in used:
            chosen[line] = typed
            used.add(typed)
    return chosen


def same_purchase(lines: Sequence[Entry], typed: Sequence[Entry]) -> dict[int, int]:
    """Linha do arquivo → o digitado que já é ela."""
    by_amount: dict[Decimal, list[int]] = {}
    by_number: dict[tuple[int, int], list[int]] = {}
    for j, entry in enumerate(typed):
        if entry.installment is None:
            by_amount.setdefault(entry.amount, []).append(j)
        else:
            by_number.setdefault(entry.installment, []).append(j)
    found = []
    for i, line in enumerate(lines):
        if line.installment is None:
            near, limit = by_amount.get(line.amount, []), SAME_DAYS
        else:
            near, limit = by_number.get(line.installment, []), INSTALLMENT_DAYS
        for j in near:
            gap = abs((line.day - typed[j].day).days)
            if line.installment is None and typed[j].exact_day and gap > 0:
                continue
            if gap <= limit and _close(line.amount, typed[j].amount):
                found.append((abs(line.amount - typed[j].amount), gap, i, j))
    return _pairs(found)


def later_installment(lines: Sequence[Entry], typed: Sequence[Entry]) -> dict[int, int]:
    """Linha com uma parcela posterior → a parcela digitada da mesma compra."""
    by_total: dict[int, list[int]] = {}
    for j, entry in enumerate(typed):
        if entry.installment is not None:
            by_total.setdefault(entry.installment[1], []).append(j)
    found = []
    for i, line in enumerate(lines):
        if line.installment is None:
            continue
        number, total = line.installment
        for j in by_total.get(total, []):
            first, _ = typed[j].installment or (0, 0)
            # A fatura traz a data da compra em todas as parcelas, ou a do mês de cada uma.
            days = (typed[j].day, add_months(typed[j].day, number - first))
            gap = min(abs((line.day - day).days) for day in days)
            if first < number and gap <= INSTALLMENT_DAYS and _close(line.amount, typed[j].amount):
                found.append((abs(line.amount - typed[j].amount), gap, i, j))
    return _pairs(found)
