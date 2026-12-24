"""Histórico público de um ativo: proventos por ação e desdobramentos desde 2000.

Vale para qualquer ativo com cotação no Yahoo (B3 e exterior), tenha a pessoa ou não. Não
lê nem grava nada da carteira: só o código sai, com o mesmo período para todos, então o
pedido não conta quando a pessoa começou a investir.

- O valor por ação é o **da época**. Para comparar anos, o total de cada ano vem em ações de
  hoje: cada valor dividido pelos desdobramentos que vieram depois dele.
- Bruto: sem descontar imposto (JCP e retenção no exterior).
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from typing import Protocol

from carteira.domain.market import DividendHistoryProvider, SplitHistoryProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency

SINCE = date(2000, 1, 1)
_STEP = Decimal("0.000001")
_YEAR = timedelta(days=365)


class PublicHistoryProvider(DividendHistoryProvider, SplitHistoryProvider, Protocol):
    """Proventos e desdobramentos do mesmo provedor."""


@dataclass(frozen=True, slots=True)
class YearTotal:
    year: int
    per_share: Decimal  # em ações de hoje
    payments: int


@dataclass(frozen=True, slots=True)
class PublicHistory:
    dividends: list[tuple[date, Decimal]]  # (data-ex, por ação da época), do mais novo
    splits: list[tuple[date, Fraction]]  # (data-ex, ações novas por antiga), do mais novo
    years: list[YearTotal]  # do mais novo
    last_12_months: Decimal  # por ação de hoje, com data-ex nos últimos 12 meses


def load_history(
    provider: PublicHistoryProvider, ticker: str, currency: Currency, *, today: date
) -> PublicHistory | None:
    """`None` quando o provedor não respondeu uma das duas partes: metade do histórico
    pareceria "nunca pagou" ou "nunca desdobrou"."""
    dividends = provider.dividends({ticker: (currency, SINCE, today)}).get(ticker)
    if dividends is None:
        return None
    splits = provider.splits({ticker: currency}).get(ticker)
    if splits is None:
        return None
    recent = [(day, amount) for day, amount in dividends if today - _YEAR < day <= today]
    return PublicHistory(
        sorted(dividends, reverse=True),
        sorted(splits, reverse=True),
        _years(dividends, splits),
        sum((total.per_share for total in _years(recent, splits)), Decimal(0)),
    )


def _years(
    dividends: list[tuple[date, Decimal]], splits: list[tuple[date, Fraction]]
) -> list[YearTotal]:
    totals: defaultdict[int, Decimal] = defaultdict(Decimal)
    payments: defaultdict[int, int] = defaultdict(int)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day, amount in dividends:
            value = amount
            for split_day, ratio in splits:
                if split_day > day:
                    value = value * ratio.denominator / ratio.numerator
            totals[day.year] += value
            payments[day.year] += 1
        return [
            YearTotal(year, totals[year].quantize(_STEP, rounding=ROUND_HALF_EVEN), payments[year])
            for year in sorted(totals, reverse=True)
        ]
