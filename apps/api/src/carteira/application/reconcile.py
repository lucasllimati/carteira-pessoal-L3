"""Casamento entre fontes: o mesmo negócio no extrato de Movimentação e em outra fonte.

A Movimentação da B3 traz a data de **liquidação**; o Excel de Negociação, o modelo
CSV e os lançamentos manuais trazem a data do **pregão**. Um par casa quando ativo,
lado, quantidade, preço e moeda são iguais e o pregão fica até 7 dias antes da
liquidação (cobre D+1/D+2 com feriados e fins de semana). Cada lançamento salvo casa
no máximo uma vez.

Limitação: se a B3 juntar vários negócios do dia numa liquidação só, a quantidade não
bate e o par não é reconhecido (ver README, "Duas fontes").
"""

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal

from carteira.domain.ledger import Trade, TradeSide

MOVIMENTACAO = "b3_movimentacao"
SETTLEMENT_WINDOW = timedelta(days=7)

type _Key = tuple[str, TradeSide, Decimal, Decimal, str]


def _key(trade: Trade) -> _Key:
    return (
        trade.ticker,
        trade.side,
        trade.quantity.normalize(),
        trade.unit_price.amount.normalize(),
        trade.unit_price.currency.value,
    )


def _match(
    candidates: Sequence[Trade],
    pool: Sequence[Trade],
    *,
    candidate_is_settlement: bool,
) -> set[int]:
    by_key: defaultdict[_Key, list[date]] = defaultdict(list)
    for trade in pool:
        by_key[_key(trade)].append(trade.trade_date)
    for dates in by_key.values():
        dates.sort()
    matched: set[int] = set()
    for index, trade in enumerate(candidates):
        found = by_key.get(_key(trade))
        if not found:
            continue
        # Liquidação nova: pregão salvo em [liquidação - 7, liquidação].
        # Negócio novo: liquidação salva em [pregão, pregão + 7].
        low, high = (
            (trade.trade_date - SETTLEMENT_WINDOW, trade.trade_date)
            if candidate_is_settlement
            else (trade.trade_date, trade.trade_date + SETTLEMENT_WINDOW)
        )
        position = bisect_left(found, low)
        if position < len(found) and found[position] <= high:
            del found[position]  # cada lançamento salvo casa uma vez só
            matched.add(index)
    return matched


def settled_duplicates(
    settlements: Sequence[Trade], saved: Sequence[tuple[Trade, str | None]]
) -> set[int]:
    """Liquidações novas (Movimentação) que já estão salvas por outra fonte."""
    pool = [trade for trade, source in saved if source != MOVIMENTACAO]
    return _match(settlements, pool, candidate_is_settlement=True)


def traded_duplicates(
    trades: Sequence[Trade], saved: Sequence[tuple[Trade, str | None]]
) -> set[int]:
    """Negócios novos (Negociação, CSV) que já vieram pelo extrato de Movimentação."""
    pool = [trade for trade, source in saved if source == MOVIMENTACAO]
    return _match(trades, pool, candidate_is_settlement=False)
