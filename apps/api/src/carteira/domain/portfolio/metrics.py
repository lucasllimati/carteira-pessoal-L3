"""Números de uma posição além do preço médio: proventos, preço teto e Bazin.

- Resultado com proventos = valor de mercado - valor aplicado + proventos recebidos
  do ativo; o % é sobre o valor aplicado.
- Distância até o preço teto = (teto - preço) / teto x 100: positivo = o preço está
  abaixo do teto (dá para comprar dentro do critério da pessoa); negativo = acima.
- Sugestão pelo método Bazin: preço teto = proventos por ação dos últimos 12 meses /
  dividend yield desejado (6% no método original). É só uma sugestão: o preço teto
  é sempre o que a pessoa cadastrar.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.income import IncomeEvent
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money

_HUNDRED = Decimal(100)
BAZIN_YIELD_PCT = Decimal(6)


def total_return(market_value: Money, cost: Money, income: Money) -> tuple[Money, Decimal | None]:
    """(Resultado com proventos, % sobre o valor aplicado)."""
    result = market_value - cost + income
    if cost.amount <= 0:
        return result, None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return result, result.amount / cost.amount * _HUNDRED


def ceiling_gap_pct(ceiling: Money, price: Money) -> Decimal | None:
    """Quanto o preço está abaixo (+) ou acima (-) do preço teto, em % do teto."""
    if ceiling.currency != price.currency or ceiling.amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (ceiling.amount - price.amount) / ceiling.amount * _HUNDRED


def dividends_per_share(
    events: Iterable[IncomeEvent], *, since: date, quantity_now: Decimal
) -> Decimal | None:
    """Proventos por ação pagos desde `since`: cada pagamento ÷ a quantidade dele (sem
    quantidade informada, a quantidade atual)."""
    total = Decimal(0)
    found = False
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for event in events:
            if event.pay_date < since:
                continue
            quantity = event.quantity if event.quantity is not None else quantity_now
            if quantity <= 0:
                continue
            total += event.amount.amount / quantity
            found = True
    return total if found else None


def bazin_ceiling(
    dividend_per_share: Decimal, yield_pct: Decimal = BAZIN_YIELD_PCT
) -> Decimal | None:
    """Preço teto pelo método Bazin; sem proventos ou yield positivo, não há sugestão."""
    if dividend_per_share <= 0 or yield_pct <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return dividend_per_share / (yield_pct / _HUNDRED)
