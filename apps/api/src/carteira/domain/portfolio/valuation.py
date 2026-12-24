"""Valorização das posições a preço de mercado (resultado não realizado)."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext

from carteira.domain.market import Quote
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.position import Position

_HUNDRED = Decimal(100)


@dataclass(frozen=True, slots=True)
class ValuedPosition:
    position: Position
    quote: Quote | None
    market_value: Money | None
    unrealized_profit: Money | None
    unrealized_pct: Decimal | None

    @property
    def current_value(self) -> Money:
        """Valor atual estimado: valor de mercado quando há cotação, senão o custo."""
        return self.market_value if self.market_value is not None else self.position.total_cost


def value_positions(
    positions: Iterable[Position], quotes: Mapping[str, Quote]
) -> list[ValuedPosition]:
    """Valor de mercado = quantidade x cotação; resultado = valor de mercado - custo.

    Cotação ausente ou em moeda diferente da posição: posição fica sem dados de mercado.
    Percentual só existe quando o custo é positivo.
    """
    valued: list[ValuedPosition] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for position in positions:
            quote = quotes.get(position.ticker)
            if quote is None or quote.price.currency != position.total_cost.currency:
                valued.append(ValuedPosition(position, None, None, None, None))
                continue
            market_value = quote.price * position.quantity
            profit = market_value - position.total_cost
            cost = position.total_cost.amount
            pct = profit.amount / cost * _HUNDRED if cost > 0 else None
            valued.append(ValuedPosition(position, quote, market_value, profit, pct))
    return valued


def allocation_weights(
    valued: Iterable[ValuedPosition], others: Iterable[Money] = ()
) -> dict[str, Decimal]:
    """Peso (%) de cada ativo no valor atual estimado da sua moeda.

    `others`: o valor do que a pessoa tem fora da bolsa (renda fixa, fundos, conta), que
    entra no total. É a mesma base das classes: o ativo e a classe se comparam.
    Moedas não se misturam (sem câmbio aqui): BRL e USD somam 100% cada uma.
    """
    items = list(valued)
    totals: dict[Currency, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in items:
            value = item.current_value
            totals[value.currency] = totals.get(value.currency, Decimal(0)) + value.amount
        for other in others:
            totals[other.currency] = totals.get(other.currency, Decimal(0)) + other.amount
        return {
            item.position.ticker: (
                item.current_value.amount / totals[item.current_value.currency] * _HUNDRED
                if totals[item.current_value.currency] > 0
                else Decimal(0)
            )
            for item in items
        }
