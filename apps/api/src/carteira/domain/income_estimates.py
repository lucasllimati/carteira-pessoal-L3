"""Provento estimado pelo histórico por ação (ADR 0025): datas e quem ele substitui.

- `com_date`: o último dia útil antes da data-ex. Quem tinha o ativo no fim dele recebe.
- `covered`: o valor real (ou o anúncio da B3) que chegou toma o lugar do estimado do mesmo
  provento. Com a data com, vale a mais próxima até `SAME_EVENT_DAYS` dias. Sem ela, a
  última data com antes do pagamento, dentro do prazo usual entre as duas: FIIs pagam no
  mês seguinte (`FII_PAY_DAYS`), empresas em até alguns meses (`PAY_DAYS`). Cada pagamento
  cobre um estimado só; dois no mesmo dia (dividendo e JCP) contam como um, porque o
  histórico por ação soma os dois.
- `withheld_abroad`: o imposto que os EUA retêm do dividendo em dólar (30%, regra
  `US_DIVIDEND_WITHHOLDING`), para estimar o que caiu na conta. Em reais, zero. É uma
  aproximação para todo ativo em dólar: o fundo de títulos do governo americano pode ter
  parte isenta (§ 871(k)) e a empresa de outro país segue a regra de lá (dúvida 34).
"""

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency
from carteira.domain.tax.rules import US_DIVIDEND_WITHHOLDING, in_force

SAME_EVENT_DAYS = 7
FII_PAY_DAYS = 31
PAY_DAYS = 120
_SATURDAY = 5


@dataclass(frozen=True, slots=True)
class Estimate[K]:
    key: K
    ticker: str
    com_date: date


def com_date(ex_date: date) -> date:
    day = ex_date - timedelta(days=1)
    while day.weekday() >= _SATURDAY:
        day -= timedelta(days=1)
    return day


def withheld_abroad(currency: Currency, day: date) -> Decimal:
    """Alíquota retida lá fora de um dividendo com data `day`, para a estimativa."""
    if currency is not Currency.USD:
        return Decimal(0)
    return in_force(US_DIVIDEND_WITHHOLDING, day)


def same_event(first: date, second: date) -> bool:
    """Duas datas do mesmo provento (as fontes divergem em alguns dias)."""
    return abs(first - second) <= timedelta(days=SAME_EVENT_DAYS)


def nearby(day: date) -> list[date]:
    """Os dias que `same_event` aceita: num feriado, as fontes dão datas com diferentes."""
    return [day + timedelta(days=n) for n in range(-SAME_EVENT_DAYS, SAME_EVENT_DAYS + 1)]


def covered[K](estimates: Sequence[Estimate[K]], real: Iterable[IncomeEvent]) -> set[K]:
    """Os estimados que os proventos reais de `real` substituem."""
    by_ticker: dict[str, list[Estimate[K]]] = {}
    for estimate in estimates:
        by_ticker.setdefault(estimate.ticker, []).append(estimate)
    for group in by_ticker.values():
        group.sort(key=lambda e: e.com_date)
    dates = {ticker: [e.com_date for e in group] for ticker, group in by_ticker.items()}
    payments = {
        (event.ticker, event.pay_date, event.ex_date, event.kind is IncomeKind.FII_INCOME)
        for event in real
        if event.ticker in by_ticker
    }
    taken: set[K] = set()
    for ticker, pay_date, ex_date, is_fund in sorted(
        payments, key=lambda p: (p[0], p[1], p[2] or p[1], p[3])
    ):
        # Só as datas do prazo, por bisseção: o custo não cresce com o histórico inteiro.
        near = timedelta(days=SAME_EVENT_DAYS)
        window = timedelta(days=FII_PAY_DAYS if is_fund else PAY_DAYS)
        since, until = (
            (pay_date - window, pay_date) if ex_date is None else (ex_date - near, ex_date + near)
        )
        days = dates[ticker]
        free = [
            e
            for e in by_ticker[ticker][bisect_left(days, since) : bisect_right(days, until)]
            if e.key not in taken
        ]
        if free:
            target = ex_date or pay_date
            taken.add(min(free, key=lambda e: abs(e.com_date - target)).key)
    return taken
