"""E se eu não tivesse vendido? (ideia A5): cada venda contra ter ficado com as ações.

- As ações de hoje são as vendidas vezes os desdobramentos e bonificações com data-ex depois
  da venda.
- Os proventos perdidos são os com data-ex depois da venda, pela quantidade de cada época. O
  valor público é por ação daquele dia; no mesmo dia de um desdobramento, já é por ação nova.
- Bruto dos dois lados: sem o imposto da venda, do JCP nem o de vender hoje.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money
from carteira.domain.portfolio.position import SaleResult

_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Unsold:
    sale: SaleResult
    quantity_now: Decimal
    value_now: Money
    income: Money

    @property
    def difference(self) -> Money:
        """Positivo: ter ficado renderia mais. Negativo: a venda foi melhor."""
        return self.value_now + self.income - self.sale.proceeds


def if_not_sold(
    sale: SaleResult,
    price: Decimal,
    dividends: Sequence[tuple[date, Decimal]],
    splits: Sequence[tuple[date, Fraction]],
    *,
    today: date,
) -> Unsold:
    """`price` é o de agora, na moeda da venda."""

    def held(day: date) -> Decimal:
        ratio = Fraction(1)
        for ex_date, factor in splits:
            if sale.trade_date < ex_date <= day:
                ratio *= factor
        return sale.quantity * ratio.numerator / ratio.denominator

    currency = sale.proceeds.currency
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        quantity = held(today)
        income = sum(
            (
                per_share * held(ex_date)
                for ex_date, per_share in dividends
                if sale.trade_date < ex_date <= today
            ),
            Decimal(0),
        )
        value = (quantity * price).quantize(_CENT, rounding=ROUND_HALF_EVEN)
        lost = income.quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return Unsold(sale, quantity, Money(value, currency), Money(lost, currency))
