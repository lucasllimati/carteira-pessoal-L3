"""Séries mensais derivadas do ledger: aportes (compras e vendas) e valor aplicado.

`money_in` é a definição única de "dinheiro novo" (compras - vendas), usada também na
série de valor (`value_history.ValuePoint.contributed`).

- `bought`: compras do mês (preço x quantidade + custos).
- `sold`: vendas do mês pelo valor líquido (preço x quantidade - custos).
- `invested`: custo das posições abertas no fim do mês, o "valor aplicado". Sobe com
  as compras e desce pelo custo baixado nas vendas (não pelo valor da venda).
  Desdobramentos não mudam o custo.
- Eventos da B3: a subscrição é dinheiro novo (entra em `bought` e no aplicado); a
  bonificação só sobe o aplicado pelo custo atribuído (não sai do bolso); desdobro e
  grupamento não mudam nada.

Os meses vão do primeiro lançamento até `until` (ou o último lançamento), sem
buracos: um mês sem negócios repete o valor aplicado do mês anterior.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import replay


@dataclass(frozen=True, slots=True)
class MonthlyFlow:
    month: YearMonth
    currency: Currency
    bought: Money
    sold: Money
    invested: Money


# Eventos em que dinheiro sai do bolso (subscrição) ou volta (amortização).
_CASH_EVENTS = frozenset({CorporateEventKind.SUBSCRIPTION, CorporateEventKind.AMORTIZATION})


@dataclass(frozen=True, slots=True)
class MoneyIn:
    """Dinheiro novo de um lançamento: positivo saiu do bolso, negativo voltou."""

    day: date
    ticker: str
    amount: Money


def money_in(entries: Iterable[LedgerEntry]) -> list[MoneyIn]:
    """A definição única de "dinheiro novo": compras com custos e subscrições menos o
    líquido das vendas e o capital devolvido em amortizações (as mesmas contas de `bought`
    e `sold` abaixo). Bonificação,
    desdobro e grupamento não saem do bolso."""
    flows: list[MoneyIn] = []
    for step in replay(entries):
        entry = step.entry
        if isinstance(entry, CorporateEvent):
            if entry.kind in _CASH_EVENTS and entry.added_cost.amount:
                flows.append(MoneyIn(entry.event_date, entry.ticker, entry.added_cost))
            continue
        if not isinstance(entry, Trade):
            continue
        if entry.side is TradeSide.BUY:
            flows.append(MoneyIn(entry.trade_date, entry.ticker, entry.gross_value + entry.fees))
        else:
            for sale in step.sales:
                flows.append(
                    MoneyIn(
                        entry.trade_date,
                        entry.ticker,
                        Money.zero(sale.proceeds.currency) - sale.proceeds,
                    )
                )
    return flows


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
        if isinstance(step.entry, CorporateEvent):
            event = step.entry
            if event.added_cost.amount == 0:
                continue
            month = YearMonth.from_date(event.event_date)
            first = month if first is None else min(first, month)
            last = month if last is None else max(last, month)
            zero = Money.zero(event.currency)
            key = (month, event.currency)
            if event.kind is CorporateEventKind.SUBSCRIPTION:
                bought[key] = bought.get(key, zero) + event.added_cost
            elif event.kind is CorporateEventKind.AMORTIZATION:
                sold[key] = sold.get(key, zero) - event.added_cost
            running[event.currency] = running.get(event.currency, zero) + event.added_cost
            invested_at[key] = running[event.currency]
            continue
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
        else:
            # Venda com day trade traz duas partes (casada no dia e da posição).
            for sale in step.sales:
                sold[key] = sold.get(key, zero) + sale.proceeds
                running[currency] = running.get(currency, zero) - sale.cost_basis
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
