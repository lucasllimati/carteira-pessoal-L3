"""Posição de direitos e recibos de subscrição (ADR 0030).

Os direitos (HGLG12, ABCB1) e recibos (HGLG13, ABCB9) ficam **fora do ledger**: não
entram em posição, preço médio nem alocação. Esta é a visão do que a pessoa tem deles,
a partir das linhas do extrato de Movimentação da B3.

- Direito recebido, comprado ou recibo creditado soma; vendido, exercido, não exercido
  ou convertido baixa (nunca abaixo de zero: a sobra é ignorada).
- A "Atualização" do código principal (`Conversion`: o recibo virou cota ou ação) baixa
  os recibos da mesma raiz que já existiam naquele dia, do mais antigo ao mais novo.
- No mesmo dia: entradas, depois saídas, depois conversões.
- `bought` e `sold` somam quantidade x preço das linhas com preço; sem preço, a
  quantidade conta e `sold_without_price` avisa que o valor da venda falta.

A venda de **direitos** entra no IR mensal (`rights_sales`, caso direitos-001, dúvida 32):
custo zero do direito recebido, o preço do comprado, baixa pelo custo médio. A venda de
recibos fica fora, com o aviso (`receipt_sales`; a fonte não trata deles).
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from typing import Literal

from carteira.domain.asset_group import code_parts, rights_target
from carteira.domain.money import Currency, Money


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


@dataclass(frozen=True, slots=True)
class RightsSale:
    """Venda de direito de subscrição para o IR mensal (caso direitos-001).

    `gross` = quantidade x preço da linha do extrato; `None` quando a linha veio sem preço
    (fica fora da apuração, com aviso). `cost` = custo médio dos direitos baixados: zero
    para o recebido, o preço para o comprado (`cost_pending` quando a compra veio sem preço).
    """

    day: date
    ticker: str
    quantity: Decimal
    gross: Money | None
    cost: Money
    cost_pending: bool

    @property
    def profit(self) -> Money | None:
        return None if self.gross is None else self.gross - self.cost


_CENT = Decimal("0.01")


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_EVEN)


@dataclass(slots=True)
class _Lot:
    quantity: Decimal = Decimal(0)
    cost: Decimal = Decimal(0)
    pending: bool = False


def rights_sales(moves: Sequence[RightsMove]) -> list[RightsSale]:
    """As vendas de direitos (não recibos), em ordem, cada uma com o custo médio baixado.

    No mesmo dia, entradas antes das saídas (como na posição). Exercício, sobra não
    exercida e conversão também baixam pelo médio, sem resultado. Venda maior que o que
    se tem (extrato incompleto): o valor vendido inteiro conta, o custo é só o que havia e
    a venda fica com o custo a informar. Zerado o código, o lote recomeça (os códigos se
    repetem em ofertas de anos diferentes).
    """
    steps = sorted(
        (
            (one.day, 0 if one.kind in INCOMING else 1, order, one)
            for order, one in enumerate(moves)
            if not is_receipt_code(one.ticker)
        ),
        key=lambda step: step[:3],
    )
    lots: defaultdict[str, _Lot] = defaultdict(_Lot)
    sales: list[RightsSale] = []
    for *_, item in steps:
        lot = lots[item.ticker]
        if item.kind in INCOMING:
            lot.quantity += item.quantity
            if item.kind is RightsMoveKind.BOUGHT:
                if item.unit_price is None:
                    lot.pending = True
                else:
                    lot.cost += _cents(item.unit_price.amount * item.quantity)
            continue
        taken = min(item.quantity, lot.quantity)
        share = _cents(lot.cost * taken / lot.quantity) if lot.quantity > 0 else Decimal(0)
        pending = lot.pending or item.quantity > lot.quantity
        lot.quantity -= taken
        lot.cost -= share
        if lot.quantity == 0:
            lots[item.ticker] = _Lot()
        if item.kind is not RightsMoveKind.SOLD:
            continue
        sales.append(
            RightsSale(
                day=item.day,
                ticker=item.ticker,
                quantity=item.quantity,
                gross=None
                if item.unit_price is None
                else Money(
                    _cents(item.unit_price.amount * item.quantity), item.unit_price.currency
                ),
                cost=Money(share, Currency.BRL),
                cost_pending=pending,
            )
        )
    return sales


def receipt_sales(moves: Sequence[RightsMove]) -> list[RightsMove]:
    """As vendas de recibos de subscrição: ficam fora do IR mensal, com o aviso (dúvida 32)."""
    return [one for one in moves if one.kind is RightsMoveKind.SOLD and is_receipt_code(one.ticker)]


def is_receipt_code(code: str) -> bool:
    parts = code_parts(code)
    return parts is not None and parts[1] in _RECEIPT_SUFFIXES


def rights_positions(
    moves: Sequence[RightsMove], conversions: Sequence[Conversion]
) -> list[RightsPosition]:
    """Uma posição por código, em ordem de código, com os movimentos em ordem de data."""
    book = _Book()
    for step in _steps(moves, conversions):
        book.apply(step)
    return [book.positions[code] for code in sorted(book.positions)]


def _steps(
    moves: Sequence[RightsMove], conversions: Sequence[Conversion]
) -> list[RightsMove | Conversion]:
    """Em ordem: por dia, entradas, depois saídas, depois conversões (e a ordem de chegada)."""
    steps: list[tuple[date, int, int, RightsMove | Conversion]] = []
    for order, one in enumerate(moves):
        rank = 0 if one.kind in INCOMING else 1
        steps.append((one.day, rank, order, one))
    for order, conversion in enumerate(conversions, start=len(moves)):
        steps.append((conversion.day, 2, order, conversion))
    steps.sort(key=lambda step: step[:3])
    return [step[3] for step in steps]


@dataclass(slots=True)
class _Book:
    positions: dict[str, RightsPosition] = field(default_factory=dict)
    receipts_by_root: defaultdict[str, list[RightsPosition]] = field(
        default_factory=lambda: defaultdict(list)
    )

    def apply(self, item: RightsMove | Conversion) -> None:
        if isinstance(item, Conversion):
            _convert(item, self.receipts_by_root)
            return
        position = self.positions.get(item.ticker)
        if position is None:
            position = _new(item.ticker)
            self.positions[item.ticker] = position
            parts = code_parts(item.ticker)
            if position.kind == "receipt" and parts is not None:
                self.receipts_by_root[parts[0]].append(position)
        _apply(position, item)


def rights_held_at(
    moves: Sequence[RightsMove],
    conversions: Sequence[Conversion],
    pairs: Iterable[tuple[str, date]],
) -> dict[tuple[str, date], Decimal]:
    """Quantos direitos ou recibos de cada código a pessoa tinha no fim de cada dia (para
    conferir o rendimento pro rata dos recibos, pago antes da conversão). Uma passada só
    pelos movimentos, anotando a quantidade em cada dia pedido."""
    by_day: defaultdict[date, set[str]] = defaultdict(set)
    for ticker, day in pairs:
        by_day[day].add(ticker)
    steps = _steps(moves, conversions)
    book = _Book()
    held: dict[tuple[str, date], Decimal] = {}
    index = 0
    for day in sorted(by_day):
        while index < len(steps) and steps[index].day <= day:
            book.apply(steps[index])
            index += 1
        for ticker in by_day[day]:
            position = book.positions.get(ticker)
            held[(ticker, day)] = position.quantity if position is not None else Decimal(0)
    return held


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
