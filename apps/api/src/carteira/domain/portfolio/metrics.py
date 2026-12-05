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
from datetime import date, timedelta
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


def price_vs_average_pct(price: Money, average_cost: Money) -> Decimal | None:
    """Quanto a cotação está acima (+) ou abaixo (-) do preço médio, em % do PM."""
    if price.currency != average_cost.currency or average_cost.amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (price.amount - average_cost.amount) / average_cost.amount * _HUNDRED


def ceiling_gap_pct(ceiling: Money, price: Money) -> Decimal | None:
    """Quanto o preço está abaixo (+) ou acima (-) do preço teto, em % do teto."""
    if ceiling.currency != price.currency or ceiling.amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (ceiling.amount - price.amount) / ceiling.amount * _HUNDRED


def dividends_per_share(
    events: Iterable[IncomeEvent], *, since: date, until: date, quantity_now: Decimal
) -> Decimal | None:
    """Proventos por ação pagos entre `since` e `until` (inclusive).

    Um mesmo pagamento (data, tipo e data com) pode vir em várias linhas, uma por
    corretora: soma os valores e as quantidades antes de dividir. Sem a quantidade de
    alguma linha, divide pela quantidade atual.
    """
    payments: dict[tuple[date, str, date | None], list[IncomeEvent]] = {}
    for event in events:
        if since <= event.pay_date <= until:
            payments.setdefault((event.pay_date, event.kind, event.ex_date), []).append(event)
    total = Decimal(0)
    found = False
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for lines in payments.values():
            amount = sum((line.amount.amount for line in lines), Decimal(0))
            quantities = [line.quantity for line in lines]
            quantity = (
                sum((q for q in quantities if q is not None), Decimal(0))
                if all(q is not None for q in quantities)
                else quantity_now
            )
            if quantity <= 0:
                continue
            total += amount / quantity
            found = True
    return total if found else None


def rolling_year_start(today: date) -> date:
    """Primeiro dia da janela móvel de 12 meses que termina hoje."""
    try:
        start = today.replace(year=today.year - 1)
    except ValueError:  # 29 de fevereiro
        start = today.replace(year=today.year - 1, day=28)
    return start + timedelta(days=1)


def bazin_ceiling(
    dividend_per_share: Decimal, yield_pct: Decimal = BAZIN_YIELD_PCT
) -> Decimal | None:
    """Preço teto pelo método Bazin; sem proventos ou yield positivo, não há sugestão."""
    if dividend_per_share <= 0 or yield_pct <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return dividend_per_share / (yield_pct / _HUNDRED)
