"""Valor da carteira no tempo, recalculado do ledger com fechamentos públicos.

Nada do valor da pessoa é guardado: a cada pedido, as posições de cada data saem do
ledger (`positions_at`) e são multiplicadas pelo fechamento público do ativo.

- Pontos: fim de cada mês desde o primeiro lançamento e, por último, hoje.
- Preço de uma data: o último fechamento até ela, de no máximo `MAX_STALE_DAYS`
  dias antes (feriados e fins de semana). Sem preço, a posição entra pelo custo e
  conta em `without_price`, para a série não cair a zero por falta de dado.
- Os fechamentos precisam estar **sem o ajuste de desdobramento** (o ledger guarda
  as quantidades da época); o adaptador do provedor desfaz o ajuste.
- `live` (cotação de agora) vale só no último ponto.
- Proventos: soma dos recebidos até cada data, na moeda pedida.
- Limitação conhecida: o extrato da B3 registra desdobramento, grupamento e
  bonificação na data do crédito, alguns dias depois da data-ex (a do provedor). Um
  fim de mês que caia entre as duas mostra a quantidade antiga com o preço novo
  (vale baixo num desdobramento, alto num grupamento) até o crédito.
"""

from bisect import bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.position import Position, positions_at

MAX_STALE_DAYS = 10

type Closes = Mapping[str, Mapping[date, Decimal]]


@dataclass(frozen=True, slots=True)
class ValuePoint:
    point_date: date
    currency: Currency
    invested: Money
    market_value: Money
    income: Money
    without_price: int

    @property
    def gain(self) -> Money:
        """Ganho de capital se vendesse tudo nesse dia: mercado menos aplicado."""
        return self.market_value - self.invested

    @property
    def gain_pct(self) -> Decimal | None:
        """Ganho em % do aplicado, em precisão cheia; sem aplicado, não há percentual."""
        if not self.invested.amount:
            return None
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.gain.amount / self.invested.amount * 100


def month_end_points(first: date, today: date) -> list[date]:
    """Fins de mês do mês de `first` até o mês anterior ao de hoje; depois, hoje."""
    points: list[date] = []
    month, current = YearMonth.from_date(first), YearMonth.from_date(today)
    while month < current:
        points.append(month.last_day())
        month = month.shift(1)
    points.append(today)
    return points


def value_series(
    entries: Iterable[LedgerEntry],
    closes: Closes,
    points: Sequence[date],
    *,
    currency: Currency,
    include: Callable[[str], bool] = lambda _ticker: True,
    income: Iterable[IncomeEvent] = (),
    live: Mapping[str, Money] | None = None,
) -> list[ValuePoint]:
    days = sorted(points)
    if not days:
        return []
    pictures = positions_at(entries, days)
    received = sorted(
        (
            (event.pay_date, event.amount)
            for event in income
            if event.amount.currency == currency and include(event.ticker)
        ),
        key=lambda pair: pair[0],  # `Money` não tem ordem: só a data decide
    )
    lookup = _PriceLookup(closes)
    series: list[ValuePoint] = []
    zero = Money.zero(currency)
    income_total, next_income = zero, 0
    for index, (day, picture) in enumerate(zip(days, pictures, strict=True)):
        while next_income < len(received) and received[next_income][0] <= day:
            income_total = income_total + received[next_income][1]
            next_income += 1
        last = index == len(days) - 1
        series.append(
            _point(day, picture, lookup, currency, include, income_total, live if last else None)
        )
    return series


def _point(  # noqa: PLR0917 - um ponto da série com o que ele precisa
    day: date,
    picture: Mapping[str, Position],
    lookup: "_PriceLookup",
    currency: Currency,
    include: Callable[[str], bool],
    income: Money,
    live: Mapping[str, Money] | None,
) -> ValuePoint:
    invested = market = Money.zero(currency)
    without_price = 0
    for ticker, position in picture.items():
        if position.total_cost.currency != currency or not include(ticker):
            continue
        invested = invested + position.total_cost
        quote = (live or {}).get(ticker)
        price = (
            quote.amount
            if quote is not None and quote.currency == currency
            else lookup.price(ticker, day)
        )
        if price is None:
            market = market + position.total_cost
            without_price += 1
            continue
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            market = market + Money(position.quantity * price, currency)
    return ValuePoint(day, currency, invested, market, income, without_price)


class _PriceLookup:
    """Último fechamento até uma data (de no máximo `MAX_STALE_DAYS` antes), por
    bisseção nas datas ordenadas uma vez por ativo."""

    def __init__(self, closes: Closes) -> None:
        self._closes = closes
        self._days: dict[str, list[date]] = {}

    def price(self, ticker: str, day: date) -> Decimal | None:
        series = self._closes.get(ticker)
        if not series:
            return None
        days = self._days.get(ticker)
        if days is None:
            days = self._days[ticker] = sorted(series)
        index = bisect_right(days, day) - 1
        if index < 0 or days[index] < day - timedelta(days=MAX_STALE_DAYS):
            return None
        return series[days[index]]
