"""Aporte mensal planejado e feito.

Feito = dinheiro que entrou menos o que saiu no mês, em cada moeda:

- bolsa: `history.money_in` (compras com custos e subscrições menos o líquido das vendas);
- investimentos pelo valor (renda fixa, Tesouro, fundos): `holdings.cash_moves` (aportes
  menos resgates). O saldo de partida de um investimento antigo não é aporte do mês.

Vender um ativo para comprar outro, ou resgatar um CDB para aplicar em outro, se anula: só
conta o dinheiro novo. O mês pode ficar negativo (saiu mais do que entrou).

O plano vale a partir do mês em que foi definido e até o próximo: mudar o plano hoje não
reescreve o que estava combinado nos meses passados. Valor zero = sem plano dali em diante.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class PlanStep:
    start: YearMonth
    amount: Decimal  # por mês; zero = sem plano a partir daqui


@dataclass(frozen=True, slots=True)
class MonthContribution:
    month: YearMonth
    stocks: Decimal
    holdings: Decimal
    planned: Decimal | None

    @property
    def done(self) -> Decimal:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.stocks + self.holdings


def planned_for(month: YearMonth, steps: Iterable[PlanStep]) -> Decimal | None:
    """O combinado para o mês: o plano mais recente que já tinha começado."""
    latest = max((s for s in steps if s.start <= month), key=lambda s: s.start, default=None)
    return latest.amount if latest is not None and latest.amount > 0 else None


def monthly_contributions(
    stocks: Iterable[tuple[date, Decimal]],
    holdings: Iterable[tuple[date, Decimal]],
    steps: Iterable[PlanStep],
    until: YearMonth,
    months: int,
) -> list[MonthContribution]:
    """Os últimos `months` meses até `until` (inclusive), todos de uma moeda só."""
    plan = list(steps)
    by_stocks, by_holdings = _by_month(stocks), _by_month(holdings)
    return [
        MonthContribution(
            month=month,
            stocks=by_stocks.get(month, _ZERO),
            holdings=by_holdings.get(month, _ZERO),
            planned=planned_for(month, plan),
        )
        for month in month_range(until.shift(1 - months), until)
    ]


def _by_month(flows: Iterable[tuple[date, Decimal]]) -> dict[YearMonth, Decimal]:
    totals: defaultdict[YearMonth, Decimal] = defaultdict(lambda: _ZERO)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day, amount in flows:
            totals[YearMonth.from_date(day)] += amount
    return dict(totals)
