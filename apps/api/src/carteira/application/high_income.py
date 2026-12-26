"""Avisos de altas rendas do relatório anual (Lei 15.270/2025; caso altas-rendas-001).

Monta, a partir dos proventos lançados (sem os estimados), os pagamentos de dividendos
por empresa e a parte da carteira que entra na base da tributação mínima. A empresa é a
raiz do código (as quatro letras: AAAA3 e AAAA4 são a mesma empresa), sempre: o CNPJ do
cadastro pode faltar num dos códigos e separar a mesma empresa em duas.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.high_income import (
    DividendPayment,
    DividendWithholding,
    MinimumTaxAlert,
    dividend_withholding,
    minimum_tax_alert,
)

# Proventos de empresa brasileira que entram na base do art. 16-A (dividendo e JCP).
_COMPANY_CLASSES = frozenset({AssetClass.ACOES})
_BASE_KINDS = frozenset({IncomeKind.DIVIDEND, IncomeKind.JCP})


@dataclass(frozen=True, slots=True)
class HighIncome:
    withholding: list[DividendWithholding]
    minimum_tax: MinimumTaxAlert | None


def high_income(
    events: Iterable[IncomeEvent],
    classes: Mapping[str, AssetClass],
    stock_gains: Decimal,
    year: int,
) -> HighIncome:
    """Retenção mensal de dividendos e IRPFM pelo que a carteira mostra em `year`.

    `stock_gains`: ganhos em bolsa do ano (isentos e tributáveis, só os meses com ganho: não
    há fonte para abater prejuízo), que ficam na base do IRPFM (Lei 9.250/1995, art. 16-A,
    § 1º, I). O ano é o do pagamento, regime de caixa.
    """
    mine = [
        e
        for e in events
        if e.pay_date.year == year
        and e.amount.currency is Currency.BRL
        and classes.get(e.ticker) in _COMPANY_CLASSES
        and e.kind in _BASE_KINDS
        and not e.reimbursement  # pago pelo tomador das ações, não pela empresa
    ]
    payments = [
        DividendPayment(e.ticker[:4], e.pay_date, e.amount.amount)
        for e in mine
        if e.kind is IncomeKind.DIVIDEND
    ]
    base = sum((e.amount.amount for e in mine), Decimal(0)) + max(stock_gains, Decimal(0))
    return HighIncome(dividend_withholding(payments), minimum_tax_alert(year, base))
