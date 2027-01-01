"""Comparador de renda fixa: quanto sobra de cada opção no mesmo prazo (caso rf-002).

Uma aplicação só, feita hoje e resgatada inteira na data escolhida. O bruto sai da mesma
curva dos investimentos cadastrados (ADR 0020) e o líquido, do mesmo cálculo de IOF e IR
(caso rf-001). Nada é gravado e nada da pessoa sai: só as premissas do Banco Central.

As taxas (ao ano e "CDB equivalente") são calculadas sobre um valor fixo e grande, para o
centavo de um valor pequeno não mudar o percentual.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, localcontext

from carteira.application.fixed_income import Premises
from carteira.domain.fixed_income import (
    YEAR_BUSINESS_DAYS,
    Assumptions,
    Indexer,
    business_days,
    cdi_share,
    project,
)
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.tax.fixed_income import (
    NetEstimate,
    TaxRegime,
    gross_yield_for_net,
    net_estimate,
)

_RATE_BASE = Decimal(1_000_000)


@dataclass(frozen=True, slots=True)
class Option:
    indexer: Indexer
    regime: TaxRegime


@dataclass(frozen=True, slots=True)
class Outcome:
    estimate: NetEstimate
    net_annual_pct: Decimal | None  # líquida, em 252 dias úteis
    cdb_cdi_pct: Decimal | None  # % do CDI de um CDB que deixaria o mesmo líquido


def compare(
    amount: Decimal,
    today: date,
    until: date,
    options: Sequence[Option],
    assumptions: Assumptions,
) -> list[Outcome | None]:
    """Um resultado por opção, na ordem recebida; `None` sem a premissa do indexador."""
    return [_outcome(amount, today, until, option, assumptions) for option in options]


def nets_on(
    amount: Decimal,
    today: date,
    days: Sequence[date],
    options: Sequence[Option],
    assumptions: Assumptions,
) -> list[list[Decimal | None]]:
    """O líquido de cada opção se o resgate fosse em cada dia, na ordem recebida."""
    return [
        [
            None if found is None else found.net
            for found in (_estimate(amount, today, day, option, assumptions) for option in options)
        ]
        for day in days
    ]


def shifted(found: Premises, rates_pp: Decimal, ipca_pp: Decimal) -> Premises:
    """As premissas num cenário: pontos a mais (ou a menos) ao ano, nunca abaixo de zero."""

    def moved(rate: Decimal | None, points: Decimal) -> Decimal | None:
        return None if rate is None else max(Decimal(0), rate + points)

    return replace(
        found,
        cdi_annual_pct=moved(found.cdi_annual_pct, rates_pp),
        selic_annual_pct=moved(found.selic_annual_pct, rates_pp),
        ipca_12m_pct=moved(found.ipca_12m_pct, ipca_pp),
    )


def _estimate(
    amount: Decimal, today: date, until: date, option: Option, assumptions: Assumptions
) -> NetEstimate | None:
    gross = project([(today, amount)], until, option.indexer, assumptions, today)
    if gross is None:
        return None
    return net_estimate(gross.amount, [(today, amount)], option.regime, until)


def _outcome(
    amount: Decimal, today: date, until: date, option: Option, assumptions: Assumptions
) -> Outcome | None:
    estimate = _estimate(amount, today, until, option, assumptions)
    base = _estimate(_RATE_BASE, today, until, option, assumptions)
    if estimate is None or base is None:
        return None
    days = business_days(today, until)
    if days == 0:
        return Outcome(estimate, None, None)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        annual = ((base.net / _RATE_BASE) ** (Decimal(YEAR_BUSINESS_DAYS) / days) - 1) * 100
        gross_yield = gross_yield_for_net(base.net - _RATE_BASE, (until - today).days, until)
        return Outcome(estimate, annual, cdi_share(1 + gross_yield / _RATE_BASE, days, assumptions))
