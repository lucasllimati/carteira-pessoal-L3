"""Investimentos do banco contra os do app (ideia K12; ADR 0046): só mostra o que difere.

- Ação, FII, ETF e BDR: pela quantidade, somando as carteiras da pessoa. Fundo: pelo CNPJ e
  pelas cotas informadas no cadastro. Igual é igual: sem tolerância.
- O que não tem código nem CNPJ (CDB, Tesouro, previdência) vai para uma lista para conferir a
  olho, com o saldo que o banco mostra.
- O que está no app e não veio do banco não é diferença: pode estar em outra corretora.
- Nada é gravado nem corrigido sozinho: a posição sai dos lançamentos.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.connectors.pluggy.client import BankSource
from carteira.adapters.connectors.pluggy.reader import BankInvestment
from carteira.adapters.persistence.repositories import HoldingRepository, LedgerRepository
from carteira.application.finance.bank import bank_investments
from carteira.application.finance.context import Finance
from carteira.application.holdings import list_holdings
from carteira.application.imports import load_portfolio


@dataclass(frozen=True, slots=True)
class Difference:
    code: str
    name: str
    bank: Decimal
    app: Decimal


@dataclass(frozen=True, slots=True)
class Comparison:
    same: int
    different: list[Difference]
    uncompared: list[BankInvestment]


def compare(items: list[BankInvestment], owned: dict[str, Decimal]) -> Comparison:
    totals: defaultdict[str, Decimal] = defaultdict(Decimal)
    names: dict[str, str] = {}
    uncompared = []
    for item in items:
        if item.code is None or item.quantity is None:
            uncompared.append(item)
            continue
        totals[item.code] += item.quantity
        names.setdefault(item.code, item.name)
    different = [
        Difference(code, names[code], quantity, owned.get(code, Decimal(0)))
        for code, quantity in sorted(totals.items())
        if quantity != owned.get(code, Decimal(0))
    ]
    return Comparison(len(totals) - len(different), different, uncompared)


def compare_investments(
    fin: Finance, source: BankSource, ledger: LedgerRepository, holdings: HoldingRepository
) -> Comparison:
    items = bank_investments(fin, source)
    owned: defaultdict[str, Decimal] = defaultdict(Decimal)
    for position in load_portfolio(ledger, fin.user_id).state.positions.values():
        owned[position.ticker] += position.quantity
    for view in list_holdings(holdings, fin.user_id):
        if view.fund is not None and not view.summary.closed:
            owned[view.fund[0]] += view.fund[1]
    return compare(items, dict(owned))
