"""Como a carteira mudou: a foto numa data passada ao lado da de hoje.

Mesma base da série de valor (`value_series`): posições do ledger no fim do dia
(`positions_at`) vezes o fechamento público, com o mesmo limite de fechamento velho.

- Sem preço na data, a posição entra pelo custo e `at_cost` avisa (nas duas pontas).
- A cotação de agora (`live`) vale só para hoje.
- A quantidade de antes é a da época: um desdobramento aparece como quantidade maior.
- É uma comparação de tamanho e de forma, não de ganho: o dinheiro novo está dentro.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import Position, positions_at
from carteira.domain.portfolio.value_history import (
    MAX_STALE_DAYS,
    Closes,
    PriceLookup,
    position_value,
)


@dataclass(frozen=True, slots=True)
class Holding:
    """Um ativo numa das datas; sem posição, quantidade e valor zero."""

    quantity: Decimal
    value: Money
    at_cost: bool


@dataclass(frozen=True, slots=True)
class SnapshotRow:
    ticker: str
    then: Holding
    now: Holding


def compare_dates(
    entries: Iterable[LedgerEntry],
    closes: Closes,
    *,
    day: date,
    today: date,
    currency: Currency,
    include: Callable[[str], bool] = lambda _ticker: True,
    live: Mapping[str, Money] | None = None,
    max_stale_days: int | None = MAX_STALE_DAYS,
) -> list[SnapshotRow]:
    """Uma linha por ativo da moeda com posição em `day` ou hoje, em ordem de código."""
    if day >= today:
        raise ValueError("A data precisa ser anterior a hoje.")
    before, after = positions_at(entries, [day, today])
    lookup = PriceLookup(closes, max_stale_days)

    def at(picture: Mapping[str, Position], ticker: str, when: date) -> Holding:
        position = picture.get(ticker)
        held = position is not None and position.total_cost.currency == currency
        quote = (live or {}).get(ticker) if when == today else None
        value, priced = position_value(position, when, lookup, currency, quote)
        return Holding(
            position.quantity if held and position is not None else Decimal(0), value, not priced
        )

    rows = [
        SnapshotRow(ticker, at(before, ticker, day), at(after, ticker, today))
        for ticker in sorted({*before, *after})
        if include(ticker)
    ]
    return [row for row in rows if row.then.quantity or row.now.quantity]
