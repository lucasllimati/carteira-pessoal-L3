"""Casamento entre fontes: o mesmo negócio no extrato de Movimentação e em outra fonte.

A Movimentação da B3 traz a data de **liquidação**; o Excel de Negociação, o modelo
CSV e os lançamentos manuais trazem a data do **pregão**. Regras:

1. Par exato: ativo, lado, quantidade, preço e moeda iguais, com o pregão até 7 dias
   antes da liquidação (cobre D+1/D+2 com feriados e fins de semana).
2. Par por soma: a B3 pode juntar os negócios do mesmo dia numa liquidação só. Os
   negócios de um mesmo pregão (ativo, lado e moeda) somam a quantidade e o valor da
   liquidação (valor com folga de meio centavo por ação, pelo preço médio arredondado).
3. Cada lançamento salvo casa uma vez; os candidatos são examinados do mais antigo
   para o mais novo (o extrato da B3 vem do mais recente para o mais antigo).
4. Sem par, mas com o mesmo ativo e lado na janela: conta como possível duplicata,
   para avisar a pessoa em vez de gravar calado.
5. O negócio que uma nota de corretagem criou (ADR 0028) já tem o pregão: um negócio novo
   (Negociação, CSV) igual a ele, no mesmo dia, é o mesmo e não entra de novo.
"""

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.adapters.persistence.repositories import NOTE_SOURCE
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

MOVIMENTACAO = "b3_movimentacao"
SETTLEMENT_WINDOW = timedelta(days=7)
_CENT = Decimal("0.01")
_HALF_CENT = Decimal("0.005")
_GROUP = 2  # soma só faz sentido com dois negócios ou mais

type _Key = tuple[str, TradeSide, Decimal, Decimal, str]
type _Side = tuple[str, TradeSide, str]


@dataclass(frozen=True, slots=True)
class SourceMatch:
    # Candidato (índice na lista nova) -> lançamento salvo que já o representa (índice
    # na lista salva). Vários candidatos podem apontar para o mesmo salvo (soma).
    duplicates: dict[int, int] = field(default_factory=dict)
    near_misses: int = 0  # sem par, mas com o mesmo ativo e lado na janela


def _key(trade: Trade) -> _Key:
    return (
        trade.ticker,
        trade.side,
        trade.quantity.normalize(),
        trade.unit_price.amount.normalize(),
        trade.unit_price.currency.value,
    )


def _side(trade: Trade) -> _Side:
    return (trade.ticker, trade.side, trade.unit_price.currency.value)


def _value(trade: Trade) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return trade.quantity * trade.unit_price.amount


def _close(a: Decimal, b: Decimal, quantity: Decimal) -> bool:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return abs(a - b) <= max(_CENT, quantity * _HALF_CENT)


def _window(trade: Trade, *, candidate_is_settlement: bool) -> tuple[date, date]:
    # Liquidação nova: pregão salvo em [liquidação - 7, liquidação].
    # Negócio novo: liquidação salva em [pregão, pregão + 7].
    day = trade.trade_date
    if candidate_is_settlement:
        return (day - SETTLEMENT_WINDOW, day)
    return (day, day + SETTLEMENT_WINDOW)


def _match(
    candidates: Sequence[Trade],
    pool: Sequence[tuple[int, Trade]],
    *,
    candidate_is_settlement: bool,
) -> SourceMatch:
    order = sorted(range(len(candidates)), key=lambda i: (candidates[i].trade_date, i))
    used: set[int] = set()
    duplicates: dict[int, int] = {}

    # 1) Pares exatos, por chave e busca binária na janela.
    by_key: defaultdict[_Key, list[tuple[date, int]]] = defaultdict(list)
    for saved_index, trade in pool:
        by_key[_key(trade)].append((trade.trade_date, saved_index))
    for found in by_key.values():
        found.sort()
    for index in order:
        trade = candidates[index]
        found_dates = by_key.get(_key(trade))
        if not found_dates:
            continue
        found = found_dates
        low, high = _window(trade, candidate_is_settlement=candidate_is_settlement)
        position = bisect_left(found, (low, -1))
        if position < len(found) and found[position][0] <= high:
            duplicates[index] = found[position][1]
            used.add(found[position][1])
            del found[position]

    # 2) Pares por soma (a B3 junta os negócios do dia numa liquidação).
    remaining_pool = [(i, t) for i, t in pool if i not in used]
    pending = [i for i in order if i not in duplicates]
    if candidate_is_settlement:
        _match_sums_in_pool(candidates, pending, remaining_pool, duplicates, used)
    else:
        _match_sums_of_candidates(candidates, pending, remaining_pool, duplicates, used)

    # 3) Possíveis duplicatas: sem par, mas com o mesmo ativo e lado na janela.
    near = 0
    left = [(i, t) for i, t in pool if i not in used]
    for index in order:
        if index in duplicates:
            continue
        trade = candidates[index]
        low, high = _window(trade, candidate_is_settlement=candidate_is_settlement)
        if any(_side(t) == _side(trade) and low <= t.trade_date <= high for _, t in left):
            near += 1
    return SourceMatch(duplicates=duplicates, near_misses=near)


def _match_sums_in_pool(
    candidates: Sequence[Trade],
    pending: list[int],
    pool: list[tuple[int, Trade]],
    duplicates: dict[int, int],
    used: set[int],
) -> None:
    """Liquidação nova (soma do dia) contra os negócios salvos de um mesmo pregão."""
    groups: defaultdict[tuple[_Side, date], list[tuple[int, Trade]]] = defaultdict(list)
    for saved_index, trade in pool:
        groups[(_side(trade), trade.trade_date)].append((saved_index, trade))
    for index in pending:
        settlement = candidates[index]
        low, high = _window(settlement, candidate_is_settlement=True)
        for day in sorted(d for (side, d) in groups if side == _side(settlement)):
            if not low <= day <= high:
                continue
            members = groups[(_side(settlement), day)]
            if len(members) < _GROUP:
                continue
            quantity = sum((t.quantity for _, t in members), Decimal(0))
            value = sum((_value(t) for _, t in members), Decimal(0))
            if quantity == settlement.quantity and _close(
                value, _value(settlement), settlement.quantity
            ):
                duplicates[index] = members[0][0]
                used.update(i for i, _ in members)
                del groups[(_side(settlement), day)]
                break


def _match_sums_of_candidates(
    candidates: Sequence[Trade],
    pending: list[int],
    pool: list[tuple[int, Trade]],
    duplicates: dict[int, int],
    used: set[int],
) -> None:
    """Negócios novos de um mesmo pregão contra uma liquidação salva (soma do dia)."""
    groups: defaultdict[tuple[_Side, date], list[int]] = defaultdict(list)
    for index in pending:
        trade = candidates[index]
        groups[(_side(trade), trade.trade_date)].append(index)
    for (side, day), members in sorted(groups.items(), key=lambda item: item[0][1]):
        if len(members) < _GROUP:
            continue
        quantity = sum((candidates[i].quantity for i in members), Decimal(0))
        value = sum((_value(candidates[i]) for i in members), Decimal(0))
        for saved_index, saved in pool:
            if saved_index in used or _side(saved) != side:
                continue
            if not day <= saved.trade_date <= day + SETTLEMENT_WINDOW:
                continue
            if saved.quantity == quantity and _close(value, _value(saved), quantity):
                for i in members:
                    duplicates[i] = saved_index
                used.add(saved_index)
                break


def settled_duplicates(
    settlements: Sequence[Trade], saved: Sequence[tuple[Trade, str | None]]
) -> SourceMatch:
    """Liquidações novas (Movimentação) que já estão salvas por outra fonte."""
    pool = [(i, trade) for i, (trade, source) in enumerate(saved) if source != MOVIMENTACAO]
    return _match(settlements, pool, candidate_is_settlement=True)


def traded_duplicates(
    trades: Sequence[Trade], saved: Sequence[tuple[Trade, str | None]]
) -> SourceMatch:
    """Negócios novos (Negociação, CSV) que já vieram pelo extrato de Movimentação ou que
    uma nota de corretagem criou (este, só no mesmo pregão: os dois têm a data do pregão)."""
    pool = [(i, trade) for i, (trade, source) in enumerate(saved) if source == MOVIMENTACAO]
    found = _match(trades, pool, candidate_is_settlement=False)
    noted: defaultdict[tuple[_Key, date], list[int]] = defaultdict(list)
    for i, (trade, source) in enumerate(saved):
        if source == NOTE_SOURCE:
            noted[(_key(trade), trade.trade_date)].append(i)
    duplicates = dict(found.duplicates)
    for index, trade in enumerate(trades):
        same = noted.get((_key(trade), trade.trade_date))
        if index not in duplicates and same:
            duplicates[index] = same.pop(0)
    return SourceMatch(duplicates=duplicates, near_misses=found.near_misses)
