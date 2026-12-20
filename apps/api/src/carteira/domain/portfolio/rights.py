"""Posição de direitos e recibos de subscrição (ADR 0030).

Os direitos (HGLG12, ABCB1) e recibos (HGLG13, ABCB9) ficam **fora do ledger**: não
entram em posição, preço médio, alocação nem imposto. Esta é só a visão do que a pessoa
tem deles, a partir das linhas do extrato de Movimentação da B3.

- Direito recebido, comprado ou recibo creditado soma; vendido, exercido, não exercido
  ou convertido baixa (nunca abaixo de zero: a sobra é ignorada).
- A "Atualização" do código principal (`Conversion`: o recibo virou cota ou ação) baixa
  os recibos da mesma raiz que já existiam naquele dia, do mais antigo ao mais novo.
- No mesmo dia: entradas, depois saídas, depois conversões.
- `bought` e `sold` somam quantidade x preço das linhas com preço; sem preço, a
  quantidade conta e `sold_without_price` avisa que o valor da venda falta.
"""

import heapq
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from carteira.domain.asset_group import code_parts, rights_target
from carteira.domain.money import Money


class RightsMoveKind(StrEnum):
    RECEIVED = "received"  # Direito de Subscrição (crédito)
    BOUGHT = "bought"  # compra no mercado (liquidação com preço)
    SOLD = "sold"  # venda no mercado ou cessão
    EXERCISED = "exercised"  # direito usado para subscrever
    LAPSED = "lapsed"  # direito não exercido (venceu)
    RECEIPT = "receipt"  # Recibo de Subscrição (crédito)
    CONVERTED = "converted"  # recibo baixado ao virar cota ou ação


INCOMING = frozenset({RightsMoveKind.RECEIVED, RightsMoveKind.BOUGHT, RightsMoveKind.RECEIPT})
_RECEIPT_SUFFIXES = frozenset({"9", "10", "13", "14", "15"})


@dataclass(frozen=True, slots=True)
class RightsMove:
    day: date
    ticker: str
    kind: RightsMoveKind
    quantity: Decimal
    unit_price: Money | None = None


@dataclass(frozen=True, slots=True)
class Conversion:
    """Recibo convertido no código principal (evento de subscrição do extrato)."""

    day: date
    ticker: str
    quantity: Decimal


@dataclass(slots=True)
class RightsPosition:
    ticker: str
    kind: Literal["right", "receipt"]
    main_ticker: str | None
    quantity: Decimal = Decimal(0)
    received: Decimal = Decimal(0)
    exercised: Decimal = Decimal(0)
    lapsed: Decimal = Decimal(0)
    converted: Decimal = Decimal(0)
    converted_on: date | None = None
    bought: Money | None = None
    sold: Money | None = None
    sold_without_price: bool = False
    moves: list[RightsMove] = field(default_factory=list)


def is_receipt_code(code: str) -> bool:
    parts = code_parts(code)
    return parts is not None and parts[1] in _RECEIPT_SUFFIXES


def rights_positions(
    moves: Sequence[RightsMove], conversions: Sequence[Conversion]
) -> list[RightsPosition]:
    """Uma posição por código, em ordem de código, com os movimentos em ordem de data."""
    positions: dict[str, RightsPosition] = {}
    steps: list[tuple[date, int, int, RightsMove | Conversion]] = []
    for order, one in enumerate(moves):
        rank = 0 if one.kind in INCOMING else 1
        steps.append((one.day, rank, order, one))
    for order, conversion in enumerate(conversions, start=len(moves)):
        steps.append((conversion.day, 2, order, conversion))
    heapq.heapify(steps)
    receipts_by_root: defaultdict[str, list[RightsPosition]] = defaultdict(list)
    while steps:
        *_, item = heapq.heappop(steps)
        if isinstance(item, Conversion):
            _convert(item, receipts_by_root)
            continue
        position = positions.get(item.ticker)
        if position is None:
            position = _new(item.ticker)
            positions[item.ticker] = position
            parts = code_parts(item.ticker)
            if position.kind == "receipt" and parts is not None:
                receipts_by_root[parts[0]].append(position)
        _apply(position, item)
    return [positions[code] for code in sorted(positions)]


def _new(ticker: str) -> RightsPosition:
    return RightsPosition(
        ticker=ticker,
        kind="receipt" if is_receipt_code(ticker) else "right",
        main_ticker=rights_target(ticker),
    )


def _apply(position: RightsPosition, move: RightsMove) -> None:
    position.moves.append(move)
    if move.kind in INCOMING:
        position.quantity += move.quantity
        if move.kind is RightsMoveKind.RECEIVED:
            position.received += move.quantity
        elif move.kind is RightsMoveKind.BOUGHT and move.unit_price is not None:
            position.bought = _add(position.bought, move.unit_price * move.quantity)
        return
    taken = min(move.quantity, position.quantity)
    position.quantity -= taken
    if move.kind is RightsMoveKind.EXERCISED:
        position.exercised += taken
    elif move.kind is RightsMoveKind.LAPSED:
        position.lapsed += taken
    elif move.kind is RightsMoveKind.CONVERTED:
        position.converted += taken
        position.converted_on = move.day
    elif move.unit_price is None:
        position.sold_without_price = True
    else:
        position.sold = _add(position.sold, move.unit_price * move.quantity)


def _convert(conversion: Conversion, receipts_by_root: dict[str, list[RightsPosition]]) -> None:
    parts = code_parts(conversion.ticker)
    if parts is None:
        return
    left = conversion.quantity
    for receipt in receipts_by_root.get(parts[0], []):
        if left <= 0:
            break
        taken = min(left, receipt.quantity)
        if taken <= 0:
            continue
        receipt.quantity -= taken
        receipt.converted += taken
        receipt.converted_on = conversion.day
        left -= taken


def _add(total: Money | None, value: Money) -> Money:
    return value if total is None else total + value
