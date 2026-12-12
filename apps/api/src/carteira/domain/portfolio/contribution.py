"""De onde veio o resultado: o ganho de cada ativo num período (plano 2026-12-11, 8.3).

Mesma base da série de valor (`value_series`): posições do ledger (`positions_at`)
vezes o fechamento público, com o mesmo limite de fechamento velho; sem preço, a
posição entra pelo custo. Para cada ativo:

    ganho = valor no fim - valor no início - dinheiro novo + proventos

- Início: o fim do dia `start` (ex.: 31/12 do ano anterior); sem `start`, do zero.
- Dinheiro novo (`money_in`): compras com custos menos o líquido das vendas, em
  (`start`, `end`]; proventos pagos no mesmo intervalo.
- `live` (cotação de agora) vale só para o fim.
- Ativo sem posição nas duas pontas e sem movimento no período fica de fora.
- A soma dos ganhos bate com a ponte da série de valor no mesmo período.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import localcontext

from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.history import money_in
from carteira.domain.portfolio.position import Position, positions_at
from carteira.domain.portfolio.value_history import MAX_STALE_DAYS, Closes, PriceLookup


@dataclass(frozen=True, slots=True)
class Contribution:
    ticker: str
    start: Money
    end: Money
    money_in: Money
    income: Money

    @property
    def gain(self) -> Money:
        """Valorização e resultado das vendas no período, mais os proventos."""
        return self.end - self.start - self.money_in + self.income


def contributions(
    entries: Iterable[LedgerEntry],
    closes: Closes,
    *,
    start: date | None,
    end: date,
    currency: Currency,
    include: Callable[[str], bool] = lambda _ticker: True,
    income: Iterable[IncomeEvent] = (),
    live: Mapping[str, Money] | None = None,
    max_stale_days: int | None = MAX_STALE_DAYS,
) -> list[Contribution]:
    """Uma linha por ativo da moeda, em ordem de código."""
    entries = list(entries)
    days = [start, end] if start is not None else [end]
    pictures = positions_at(entries, days)
    before: Mapping[str, Position] = pictures[0] if start is not None else {}
    after = pictures[-1]
    lookup = PriceLookup(closes, max_stale_days)

    def inside(day: date) -> bool:
        return (start is None or day > start) and day <= end

    zero = Money.zero(currency)
    flows: dict[str, Money] = {}
    for flow in money_in(entries):
        if flow.amount.currency == currency and include(flow.ticker) and inside(flow.day):
            flows[flow.ticker] = flows.get(flow.ticker, zero) + flow.amount
    received: dict[str, Money] = {}
    for event in income:
        if event.amount.currency == currency and include(event.ticker) and inside(event.pay_date):
            received[event.ticker] = received.get(event.ticker, zero) + event.amount

    def value(picture: Mapping[str, Position], ticker: str, day: date, *, now: bool) -> Money:
        position = picture.get(ticker)
        if position is None or position.total_cost.currency != currency:
            return zero
        quote = (live or {}).get(ticker) if now else None
        price = (
            quote.amount
            if quote is not None and quote.currency == currency
            else lookup.price(ticker, day)
        )
        if price is None:
            return position.total_cost
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return Money(position.quantity * price, currency)

    tickers = {ticker for ticker in (*before, *after, *flows, *received) if include(ticker)}
    rows: list[Contribution] = []
    for ticker in sorted(tickers):
        row = Contribution(
            ticker=ticker,
            start=value(before, ticker, start, now=False) if start is not None else zero,
            end=value(after, ticker, end, now=True),
            money_in=flows.get(ticker, zero),
            income=received.get(ticker, zero),
        )
        if any(m.amount for m in (row.start, row.end, row.money_in, row.income)):
            rows.append(row)
    return rows
