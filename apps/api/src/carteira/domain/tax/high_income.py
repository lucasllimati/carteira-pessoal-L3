"""Altas rendas da Lei 15.270/2025 (caso altas-rendas-001; dúvida 2).

Só avisos para a tela, nunca DARF: quem retém é a empresa pagadora, e a tributação mínima
entra no ajuste anual com a renda inteira da pessoa, que o app não conhece.

- Retenção mensal (Lei 9.250/1995, art. 6º-A, incluído pela Lei 15.270/2025, art. 2º):
  desde janeiro de 2026, lucros e dividendos pagos pela mesma empresa à mesma pessoa física
  residente acima de R$ 50.000,00 no mês retêm 10% **sobre o total**, sem deduções (§ 1º),
  somando os pagamentos do mês (§ 2º). JCP não está no texto. Ficam de fora os lucros
  apurados até 2025 com distribuição aprovada até 31/12/2025 (§ 3º), que o app não sabe
  separar: por isso é um aviso.
- Tributação mínima, IRPFM (art. 16-A): do ano-calendário de 2026 em diante, renda total
  no ano acima de R$ 600.000,00; alíquota % = renda / 60.000 - 10, chegando a 10% a partir
  de R$ 1.200.000,00 (§ 2º). Ganhos em bolsa tributados pelo ganho líquido ficam na base
  (§ 1º, I); rendimentos de FII, LCI, LCA, CRI, CRA e LIG, não (§ 1º, II a XII), nem os
  dividendos da transição (§ 1º, XII). Desconta o imposto já pago e o redutor do art. 16-B.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.tax.rules import LegalSource, NoRuleInForceError, Versioned, in_force

_LEI_15270 = "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/L15270.htm"
_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class WithholdingRule:
    threshold: Decimal  # por mês, mesma empresa; só acima dele
    rate: Decimal  # sobre o total do mês


@dataclass(frozen=True, slots=True)
class MinimumTaxRule:
    threshold: Decimal  # renda do ano; só acima dele
    full_rate_from: Decimal
    full_rate: Decimal
    divisor: Decimal  # alíquota % = renda / divisor - 10


DIVIDEND_WITHHOLDING = (
    Versioned(
        WithholdingRule(threshold=Decimal("50000.00"), rate=Decimal("0.10")),
        valid_from=date(2026, 1, 1),
        valid_to=None,
        sources=(LegalSource("Lei 9.250/1995, art. 6º-A (Lei 15.270/2025)", _LEI_15270),),
    ),
)

MINIMUM_TAX = (
    Versioned(
        MinimumTaxRule(
            threshold=Decimal("600000.00"),
            full_rate_from=Decimal("1200000.00"),
            full_rate=Decimal("0.10"),
            divisor=Decimal(60000),
        ),
        valid_from=date(2026, 1, 1),
        valid_to=None,
        sources=(LegalSource("Lei 9.250/1995, art. 16-A (Lei 15.270/2025)", _LEI_15270),),
    ),
)


@dataclass(frozen=True, slots=True)
class DividendPayment:
    payer: str  # a empresa: CNPJ, ou a raiz do código quando não há CNPJ
    pay_date: date
    amount: Decimal  # em reais


@dataclass(frozen=True, slots=True)
class DividendWithholding:
    payer: str
    month: date  # primeiro dia do mês
    total: Decimal
    withholding: Decimal  # 10% do total, centavos para cima no meio (dúvida 16)


@dataclass(frozen=True, slots=True)
class MinimumTaxAlert:
    base: Decimal
    threshold: Decimal
    rate: Decimal  # alíquota sobre a base, antes de descontar o que já foi pago


def dividend_withholding(payments: Iterable[DividendPayment]) -> list[DividendWithholding]:
    """Meses em que a mesma empresa pagou mais que o limite (art. 6º-A)."""
    totals: dict[tuple[str, date], Decimal] = defaultdict(Decimal)
    for payment in payments:
        totals[payment.payer, payment.pay_date.replace(day=1)] += payment.amount
    alerts: list[DividendWithholding] = []
    for (payer, month), total in sorted(totals.items()):
        try:
            rule = in_force(DIVIDEND_WITHHOLDING, month)
        except NoRuleInForceError:
            continue
        if total <= rule.threshold:
            continue
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            tax = (total * rule.rate).quantize(_CENT, rounding=ROUND_HALF_UP)
        alerts.append(DividendWithholding(payer, month, total, tax))
    return alerts


def minimum_tax_alert(year: int, base: Decimal) -> MinimumTaxAlert | None:
    """Aviso de IRPFM quando a renda do ano passa do limite (art. 16-A)."""
    try:
        rule = in_force(MINIMUM_TAX, date(year, 12, 31))
    except NoRuleInForceError:
        return None
    if base <= rule.threshold:
        return None
    if base >= rule.full_rate_from:
        return MinimumTaxAlert(base, rule.threshold, rule.full_rate)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        rate = (base / rule.divisor - 10) / 100
    return MinimumTaxAlert(base, rule.threshold, rate)
