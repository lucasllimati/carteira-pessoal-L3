"""Quanto a pessoa gastou para negociar: os custos lançados (corretagem, emolumentos e
taxas) de compras e vendas, somados por ano e moeda. Nunca soma moedas diferentes."""

from collections.abc import Iterable
from dataclasses import dataclass

from carteira.domain.ledger import LedgerEntry, Trade
from carteira.domain.money import Currency, Money


@dataclass(frozen=True, slots=True)
class YearCosts:
    year: int
    amount: Money


def trading_costs(entries: Iterable[LedgerEntry]) -> list[YearCosts]:
    """Do ano mais recente ao mais antigo; ano sem custo lançado fica de fora."""
    totals: dict[tuple[int, Currency], Money] = {}
    for entry in entries:
        if not isinstance(entry, Trade) or not entry.fees.amount:
            continue
        key = (entry.trade_date.year, entry.fees.currency)
        totals[key] = totals.get(key, Money.zero(entry.fees.currency)) + entry.fees
    ordered = sorted(totals.items(), key=lambda item: (-item[0][0], item[0][1].value))
    return [YearCosts(year, amount) for (year, _), amount in ordered]
