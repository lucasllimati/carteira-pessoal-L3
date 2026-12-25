"""Prejuízo que pode ser usado: o que cada posição no negativo faria no imposto se fosse
vendida hoje, inteira, pela cotação que a tela já tem.

Nenhuma regra fiscal nova: cada linha é uma simulação de "E se eu vender?" sozinha
(caso acoes-008). Vender duas juntas pode dar outro número, porque o limite de R$ 20 mil
olha as vendas do mês todo.
"""

from collections.abc import Mapping
from datetime import date

from carteira.application.sale_simulation import SaleSimulation, simulate_sale
from carteira.application.tax import KIND_OF_CLASS, TaxData
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.tax.rules import POOL_OF, TaxPool

_ZERO = Money.zero(Currency.BRL)


def losing_positions(
    data: TaxData, prices: Mapping[str, Money], today: date
) -> list[SaleSimulation]:
    """As posições em reais no negativo, da maior perda para a menor.

    Ticker fora da carteira, em outra moeda ou sem apuração mensal fica de fora.
    """
    held = build_portfolio(data.entries).positions
    results: list[SaleSimulation] = []
    for ticker, price in prices.items():
        position = held.get(ticker)
        if position is None or position.total_cost.currency is not Currency.BRL:
            continue
        if data.classes.get(ticker) not in KIND_OF_CLASS:
            continue
        if (price * position.quantity).amount >= position.total_cost.amount:
            continue
        sale = Trade(
            trade_date=today,
            ticker=ticker,
            side=TradeSide.SELL,
            quantity=position.quantity,
            unit_price=price,
            fees=_ZERO,
        )
        result = simulate_sale(data, sale, main=True)
        if result.tax is not None and result.profit.amount < 0:
            results.append(result)
    return sorted(results, key=lambda item: (item.profit.amount, item.trade.ticker))


def pool_of(data: TaxData, ticker: str) -> TaxPool:
    """O grupo em que o prejuízo do ativo se compensa (operação comum)."""
    return POOL_OF[KIND_OF_CLASS[data.classes[ticker]]]
