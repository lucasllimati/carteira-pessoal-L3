"""Gasto fora do padrão (ideia C5): um lançamento muito acima do que a categoria costuma ter.

Compara com o valor do meio (mediana) dos lançamentos anteriores da categoria: um gasto
grande no passado não muda a referência, como mudaria numa média.
"""

from collections.abc import Sequence
from decimal import Decimal
from statistics import median

MIN_HISTORY = 5  # com menos que isso ainda não há padrão
TIMES = 3
MIN_EXTRA = Decimal(100)  # abaixo disso, o triplo de um gasto pequeno não interessa


def usual_when_unusual(amount: Decimal, history: Sequence[Decimal]) -> Decimal | None:
    """O valor comum da categoria, se `amount` foge dele; `None` se está no padrão ou se
    ainda não há histórico. Valores positivos."""
    if len(history) < MIN_HISTORY:
        return None
    usual = median(history).quantize(Decimal("0.01"))
    if amount < usual * TIMES or amount - usual < MIN_EXTRA:
        return None
    return usual
