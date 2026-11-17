"""Séries mensais derivadas do ledger: aportes (compras e vendas) e valor aplicado.

- `bought`: compras do mês (preço x quantidade + custos).
- `sold`: vendas do mês pelo valor líquido (preço x quantidade - custos).
- `invested`: custo das posições abertas no fim do mês, o "valor aplicado". Sobe com
  as compras e desce pelo custo baixado nas vendas (não pelo valor da venda).
  Desdobramentos não mudam o custo.

Os meses vão do primeiro lançamento até `until` (ou o último lançamento), sem
buracos: um mês sem negócios repete o valor aplicado do mês anterior.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.ledger import LedgerEntry, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import replay


@dataclass(frozen=True, slots=True)
class MonthlyFlow:
    month: YearMonth
    currency: Currency
    bought: Money
    sold: Money
    invested: Money


def monthly_history(
    entries: Iterable[LedgerEntry], until: YearMonth | None = None
) -> list[MonthlyFlow]:
    bought: dict[tuple[YearMonth, Currency], Money] = {}
    sold: dict[tuple[YearMonth, Currency], Money] = {}
    invested_at: dict[tuple[YearMonth, Currency], Money] = {}
    running: dict[Currency, Money] = {}
    first: YearMonth | None = None
    last: YearMonth | None = None

    for step in replay(entries):
        if not isinstance(step.entry, Trade):
            continue
        trade = step.entry
        month = YearMonth.from_date(trade.trade_date)
        first = month if first is None else min(first, month)
        last = month if last is None else max(last, month)
        currency = trade.unit_price.currency
        zero = Money.zero(currency)
        key = (month, currency)
        if trade.side is TradeSide.BUY:
            cost = trade.gross_value + trade.fees
            bought[key] = bought.get(key, zero) + cost
            running[currency] = running.get(currency, zero) + cost
        elif step.sale is not None:
            sold[key] = sold.get(key, zero) + step.sale.proceeds
            running[currency] = running.get(currency, zero) - step.sale.cost_basis
        invested_at[key] = running[currency]

    if first is None or last is None:
        return []
    end = max(last, until) if until is not None else last
    flows: list[MonthlyFlow] = []
    for currency in sorted(running):
        zero = Money.zero(currency)
        carried = zero
        for month in month_range(first, end):
            key = (month, currency)
            carried = invested_at.get(key, carried)
            flows.append(
                MonthlyFlow(
                    month=month,
                    currency=currency,
                    bought=bought.get(key, zero),
                    sold=sold.get(key, zero),
                    invested=carried,
                )
            )
    return sorted(flows, key=lambda flow: (flow.month, flow.currency))
