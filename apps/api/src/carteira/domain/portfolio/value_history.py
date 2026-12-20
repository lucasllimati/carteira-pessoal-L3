"""Valor da carteira no tempo, recalculado do ledger com fechamentos públicos.

Nada do valor da pessoa é guardado: a cada pedido, as posições de cada data saem do
ledger (`positions_at`) e são multiplicadas pelo fechamento público do ativo.

- Pontos: cada pregão dos últimos 5 anos (dias úteis; feriados saem pela falta de
  fechamento), uma sexta por semana antes disso e, por último, hoje.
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
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.history import money_in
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
    # Dinheiro novo acumulado até o dia (compras com custos - vendas líquidas, `money_in`).
    contributed: Money | None = None
    # Soma das quantidades dos ativos do ponto: só faz sentido com um ativo (tela do ativo).
    quantity: Decimal = Decimal(0)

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


DAILY_YEARS = 5
_FRIDAY = 4
_WEEKEND = 5  # sábado (5) e domingo (6) não têm pregão


def daily_start(today: date) -> date:
    """Primeiro dia da parte diária da série (`DAILY_YEARS` antes de hoje)."""
    try:
        return today.replace(year=today.year - DAILY_YEARS)
    except ValueError:  # 29 de fevereiro
        return today.replace(year=today.year - DAILY_YEARS, day=28)


def series_points(first: date, today: date) -> list[date]:
    """Datas da série: cada dia útil dos últimos `DAILY_YEARS` anos (um ponto por
    pregão; feriados saem depois, quando não há fechamento de nenhum ativo), uma sexta
    por semana antes disso e, por último, hoje."""
    first_daily = daily_start(today)
    points: list[date] = []
    day = first
    while day < today:
        if day >= first_daily:
            if day.weekday() < _WEEKEND:
                points.append(day)
        elif day.weekday() == _FRIDAY:
            points.append(day)
        day += timedelta(days=1)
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
    max_stale_days: int | None = MAX_STALE_DAYS,
) -> list[ValuePoint]:
    """`max_stale_days=None`: o último fechamento vale por mais velho que seja (a
    rentabilidade não pode cair para o custo e voltar, ADR 0015)."""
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
    flows = sorted(
        (
            (flow.day, flow.amount)
            for flow in money_in(entries)
            if flow.amount.currency == currency and include(flow.ticker)
        ),
        key=lambda pair: pair[0],
    )
    lookup = PriceLookup(closes, max_stale_days)
    series: list[ValuePoint] = []
    zero = Money.zero(currency)
    income_total, next_income = zero, 0
    contributed, next_flow = zero, 0
    for index, (day, picture) in enumerate(zip(days, pictures, strict=True)):
        while next_income < len(received) and received[next_income][0] <= day:
            income_total = income_total + received[next_income][1]
            next_income += 1
        while next_flow < len(flows) and flows[next_flow][0] <= day:
            contributed = contributed + flows[next_flow][1]
            next_flow += 1
        last = index == len(days) - 1
        point = _point(
            day, picture, lookup, currency, include, income_total, live if last else None
        )
        series.append(replace(point, contributed=contributed))
    return series


def _point(  # noqa: PLR0917 - um ponto da série com o que ele precisa
    day: date,
    picture: Mapping[str, Position],
    lookup: "PriceLookup",
    currency: Currency,
    include: Callable[[str], bool],
    income: Money,
    live: Mapping[str, Money] | None,
) -> ValuePoint:
    invested = market = Money.zero(currency)
    without_price = 0
    quantity = Decimal(0)
    for ticker, position in picture.items():
        if position.total_cost.currency != currency or not include(ticker):
            continue
        invested = invested + position.total_cost
        quantity += position.quantity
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
    return ValuePoint(day, currency, invested, market, income, without_price, quantity=quantity)


class PriceLookup:
    """Último fechamento até uma data (de no máximo `max_stale_days` antes, ou sem limite
    com `None`), por bisseção nas datas ordenadas uma vez por ativo."""

    def __init__(self, closes: Closes, max_stale_days: int | None = MAX_STALE_DAYS) -> None:
        self._closes = closes
        self._max_stale = None if max_stale_days is None else timedelta(days=max_stale_days)
        self._days: dict[str, list[date]] = {}

    def price(self, ticker: str, day: date) -> Decimal | None:
        series = self._closes.get(ticker)
        if not series:
            return None
        days = self._days.get(ticker)
        if days is None:
            days = self._days[ticker] = sorted(series)
        index = bisect_right(days, day) - 1
        if index < 0 or (self._max_stale is not None and days[index] < day - self._max_stale):
            return None
        return series[days[index]]


def position_value(
    position: Position | None,
    day: date,
    lookup: PriceLookup,
    currency: Currency,
    quote: Money | None = None,
) -> tuple[Money, bool]:
    """Valor da posição no fim do dia e se havia preço: cotação de agora (`quote`), senão
    o fechamento do dia; sem preço, o custo. Outra moeda ou sem posição vale zero."""
    if position is None or position.total_cost.currency != currency:
        return Money.zero(currency), True
    price = (
        quote.amount
        if quote is not None and quote.currency == currency
        else lookup.price(position.ticker, day)
    )
    if price is None:
        return position.total_cost, False
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return Money(position.quantity * price, currency), True
