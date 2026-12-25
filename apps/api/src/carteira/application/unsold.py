"""Junta as vendas da carteira com a cotação, os proventos e os desdobramentos públicos (A5).

`recent_sales` lê o ledger numa transação curta; `compare` consulta o provedor sem conexão do
banco. Só o código do ativo sai, com o mesmo período para todos (desde `SINCE`): o pedido não
conta quando a pessoa vendeu. Day trade fica fora: a posição não chegou a existir.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.public_history import SINCE
from carteira.domain.market import DividendHistoryProvider, QuoteProvider, SplitHistoryProvider
from carteira.domain.portfolio.position import SaleResult, build_portfolio
from carteira.domain.portfolio.unsold import Unsold, if_not_sold

MAX_SALES = 40  # as mais recentes


@dataclass(frozen=True, slots=True)
class Recent:
    sales: list[SaleResult]  # da mais nova à mais antiga
    left_out: int  # além do teto


@dataclass(frozen=True, slots=True)
class Compared:
    items: list[Unsold]
    missing: list[str]  # códigos sem cotação ou sem histórico agora


def recent_sales(ledger: LedgerRepository, user_id: uuid.UUID) -> Recent:
    realized = build_portfolio(ledger.list_ledger(user_id)).realized
    sales = [sale for sale in realized if not sale.day_trade]
    sales.sort(key=lambda sale: (sale.trade_date, sale.ticker), reverse=True)
    return Recent(sales[:MAX_SALES], max(0, len(sales) - MAX_SALES))


def compare(
    sales: Sequence[SaleResult],
    quotes: QuoteProvider,
    dividends: DividendHistoryProvider,
    splits: SplitHistoryProvider,
    *,
    today: date,
) -> Compared:
    items: list[Unsold] = []
    missing: set[str] = set()
    # Um código vendido em duas moedas é pedido em cada uma.
    for currency in sorted({sale.proceeds.currency for sale in sales}, key=lambda c: c.value):
        mine = [sale for sale in sales if sale.proceeds.currency is currency]
        assets = dict.fromkeys(sorted({sale.ticker for sale in mine}), currency)
        prices = quotes.get_quotes(assets)
        # Sem cotação não há conta: não pergunta o resto.
        priced = {
            ticker: currency
            for ticker in assets
            if ticker in prices and prices[ticker].price.currency is currency
        }
        paid = (
            dividends.dividends(dict.fromkeys(priced, (currency, SINCE, today))) if priced else {}
        )
        changed = splits.splits(priced) if priced else {}
        for sale in mine:
            sale_dividends, sale_splits = paid.get(sale.ticker), changed.get(sale.ticker)
            if sale.ticker not in priced or sale_dividends is None or sale_splits is None:
                missing.add(sale.ticker)
                continue
            price = prices[sale.ticker].price.amount
            items.append(if_not_sold(sale, price, sale_dividends, sale_splits, today=today))
    items.sort(key=lambda item: (item.sale.trade_date, item.sale.ticker), reverse=True)
    return Compared(items, sorted(missing))
