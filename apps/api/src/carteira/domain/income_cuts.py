"""Rendimento de fundo imobiliário que caiu: o último mês pago contra o valor de costume.

- O valor de costume é a mediana dos meses pagos antes (até `USUAL_MONTHS`): um rendimento
  extra em junho ou dezembro não vira "costume" nem faz o mês seguinte parecer um corte.
- Os eventos chegam refeitos pelas cotas de hoje (`income_shares.at_today_shares`), então
  comprar, vender ou desdobrar não muda a comparação.
- O corte (`CUT`) é nosso, não é regra de ninguém: serve para olhar o motivo.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from statistics import median

from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

CUT = Decimal("0.90")
USUAL_MONTHS = 6
MIN_MONTHS = 3
_PER_SHARE = Decimal("0.0001")
_TENTH = Decimal("0.1")


@dataclass(frozen=True, slots=True)
class IncomeCut:
    ticker: str
    month: YearMonth
    paid: Decimal  # por cota
    usual: Decimal  # por cota
    pct: Decimal  # negativo


def income_cuts(
    events: Iterable[IncomeEvent], quantities: Mapping[str, Decimal], today: date
) -> list[IncomeCut]:
    """Só de quem segue na carteira e pagou neste mês ou no anterior: antes disso a notícia já
    é velha. O provento sem cotas conhecidas (não refeito) fica de fora."""
    months: defaultdict[str, defaultdict[YearMonth, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    oldest = YearMonth.from_date(today).previous()
    found: list[IncomeCut] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for event in events:
            held = quantities.get(event.ticker)
            if (
                event.kind is IncomeKind.FII_INCOME
                and held
                and event.quantity == held
                and event.pay_date <= today
            ):
                month = YearMonth.from_date(event.pay_date)
                months[event.ticker][month] += event.amount.amount / held
        for ticker, paid in sorted(months.items()):
            last = max(paid)
            before = [paid[month] for month in sorted(paid) if month < last][-USUAL_MONTHS:]
            if last < oldest or len(before) < MIN_MONTHS:
                continue
            usual = median(before)
            if paid[last] >= usual * CUT:
                continue
            found.append(
                IncomeCut(
                    ticker=ticker,
                    month=last,
                    paid=paid[last].quantize(_PER_SHARE, rounding=ROUND_HALF_EVEN),
                    usual=usual.quantize(_PER_SHARE, rounding=ROUND_HALF_EVEN),
                    pct=(100 * (paid[last] / usual - 1)).quantize(_TENTH, rounding=ROUND_HALF_EVEN),
                )
            )
    return found
