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
- `gain_above`: o ganho em dinheiro acima do CDI ou do IPCA, com cada entrada e saída no seu dia.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.history import money_in
from carteira.domain.portfolio.position import Position, positions_at
from carteira.domain.portfolio.value_history import (
    MAX_STALE_DAYS,
    Closes,
    PriceLookup,
    position_value,
)


@dataclass(frozen=True, slots=True)
class Contribution:
    ticker: str
    start: Money
    end: Money
    money_in: Money
    income: Money
    # Dinheiro que entrou no ativo em cada dia (negativo = venda ou provento que saiu dele).
    moves: tuple[tuple[date, Decimal], ...] = ()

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
    moves: dict[str, list[tuple[date, Decimal]]] = {}
    for flow in money_in(entries):
        if flow.amount.currency == currency and include(flow.ticker) and inside(flow.day):
            flows[flow.ticker] = flows.get(flow.ticker, zero) + flow.amount
            moves.setdefault(flow.ticker, []).append((flow.day, flow.amount.amount))
    received: dict[str, Money] = {}
    for event in income:
        if event.amount.currency == currency and include(event.ticker) and inside(event.pay_date):
            received[event.ticker] = received.get(event.ticker, zero) + event.amount
            moves.setdefault(event.ticker, []).append((event.pay_date, -event.amount.amount))

    def value(picture: Mapping[str, Position], ticker: str, day: date, *, now: bool) -> Money:
        quote = (live or {}).get(ticker) if now else None
        return position_value(picture.get(ticker), day, lookup, currency, quote)[0]

    tickers = {ticker for ticker in (*before, *after, *flows, *received) if include(ticker)}
    rows: list[Contribution] = []
    for ticker in sorted(tickers):
        row = Contribution(
            ticker=ticker,
            start=value(before, ticker, start, now=False) if start is not None else zero,
            end=value(after, ticker, end, now=True),
            money_in=flows.get(ticker, zero),
            income=received.get(ticker, zero),
            moves=tuple(moves.get(ticker, ())),
        )
        if any(m.amount for m in (row.start, row.end, row.money_in, row.income)):
            rows.append(row)
    return rows


type Index = Callable[[Sequence[date]], Sequence[Decimal | None]]


def gain_above(
    rows: Iterable[Contribution], index: Index, *, start: date | None, end: date
) -> dict[str, Decimal | None]:
    """Quanto cada ativo rendeu, em dinheiro, além do índice: o valor no fim menos o que o mesmo
    dinheiro, entrando e saindo nos mesmos dias, teria virado nele. `None` sem o índice."""
    rows = list(rows)
    opening = [] if start is None else [start]
    days = sorted({*opening, end, *(day for row in rows for day, _ in row.moves)})
    level = dict(zip(days, index(days), strict=True))
    last = level[end]
    result: dict[str, Decimal | None] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for row in rows:
            flows = [*row.moves, *((day, row.start.amount) for day in opening)]
            invested = Decimal(0)
            for day, amount in flows:
                base = level[day]
                if base is None or last is None:
                    break
                invested += amount * last / base
            else:
                result[row.ticker] = row.end.amount - invested
                continue
            result[row.ticker] = None
    return result
