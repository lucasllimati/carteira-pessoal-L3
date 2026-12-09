"""Visão consolidada da família: soma por moeda e classe, sem câmbio.

A conversão do dólar para reais fica na tela, pela PTAX (ADR 0016); aqui cada moeda é um
patrimônio separado. Classe que soma zero sai da lista.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import localcontext

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import AssetClass, classes_for

# Carteiras de outras pessoas somadas de uma vez (cada uma vira um registro na auditoria
# do dono e uma leitura do ledger dele).
MAX_FAMILY_SHARES = 20
# Somas por pessoa em 24 horas: cada uma gasta, de cada dono, uma abertura por carteira.
MAX_FAMILY_SUMS_PER_DAY = 20


@dataclass(frozen=True, slots=True)
class ClassAmount:
    asset_class: AssetClass
    amount: Money


def _order(item: ClassAmount) -> tuple[str, int]:
    currency = item.amount.currency
    known = classes_for(currency)
    position = known.index(item.asset_class) if item.asset_class in known else len(known)
    return (currency.value, position)


def sum_by_class(items: Iterable[ClassAmount]) -> list[ClassAmount]:
    totals: dict[tuple[Currency, AssetClass], Money] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in items:
            key = (item.amount.currency, item.asset_class)
            totals[key] = totals.get(key, Money.zero(key[0])) + item.amount
    summed = [ClassAmount(cls, money) for (_, cls), money in totals.items() if money.amount != 0]
    return sorted(summed, key=_order)
