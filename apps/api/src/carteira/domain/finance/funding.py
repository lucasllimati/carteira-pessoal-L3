"""De onde saiu o dinheiro de cada gasto do mês. Regra pura, sem banco.

Primeiro valem as escolhas da pessoa (a compra paga com a caixinha, a entrada escolhida num
gasto). O resto vai por ordem: os gastos por data, pagos pela primeira entrada que ainda tem
dinheiro. Depois das entradas, o que voltou da caixinha; por fim, o que a pessoa já tinha. O
que foi guardado sai da última entrada da ordem. A ordem das datas dentro do mês não importa:
o salário do dia 30 paga o mercado do dia 5.
"""

import re
import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.domain.finance.text import normalize

_ZERO = Decimal(0)


class SourceKind(StrEnum):
    INCOME = "income"
    TAKEN = "taken"  # voltou da caixinha ou dos investimentos
    BEFORE = "before"  # o que a pessoa já tinha


class TargetKind(StrEnum):
    EXPENSE = "expense"
    STORED = "stored"  # foi para a caixinha ou investimentos
    LEFT = "left"  # ficou na conta


@dataclass(frozen=True, slots=True)
class Piece:
    """Um lançamento (ou a parte dele numa categoria), sem sinal."""

    id: uuid.UUID
    category_id: uuid.UUID | None
    day: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class Flow:
    source: SourceKind
    source_id: uuid.UUID | None
    source_category: uuid.UUID | None
    target: TargetKind
    target_id: uuid.UUID | None
    target_category: uuid.UUID | None
    amount: Decimal
    chosen: bool = False  # a pessoa escolheu; não foi pela ordem


# Devolução paga antes de tudo; salário depois; lucros da empresa só completam.
_FIRST = re.compile(r"\b(reembols|devol|dividas? recebida)")
_WAGE = re.compile(r"\b(salario|pro.?labore)")
_LAST = re.compile(r"\b(lucro|dividendo)")


def default_rank(name: str | None) -> int:
    """A ordem de quem não mexeu nela, pelo nome da categoria (nulo = sem categoria)."""
    if name is None:
        return 3
    text = normalize(name).lower()
    ranks = ((_LAST, 4), (_FIRST, 0), (_WAGE, 1))
    return next((rank for pattern, rank in ranks if pattern.search(text)), 2)


def net(pieces: Iterable[Piece]) -> list[Piece]:
    """Só o que é positivo: o estorno abate os lançamentos da mesma categoria, por data."""
    rows = sorted(pieces, key=lambda p: (p.day, str(p.id)))
    back: dict[uuid.UUID | None, Decimal] = {}
    for row in rows:
        if row.amount < 0:
            back[row.category_id] = back.get(row.category_id, _ZERO) - row.amount
    found = []
    for row in rows:
        if row.amount <= 0:
            continue
        cut = min(row.amount, back.get(row.category_id, _ZERO))
        if cut:
            back[row.category_id] -= cut
        if row.amount > cut:
            found.append(replace(row, amount=row.amount - cut))
    return found


@dataclass(slots=True)
class _Slot:
    piece: Piece
    room: Decimal


class _Purse:
    """Quanto ainda há em cada origem, na ordem de gastar."""

    def __init__(self, kind: SourceKind, pieces: Sequence[Piece]) -> None:
        self.kind = kind
        self.left = [_Slot(piece, piece.amount) for piece in pieces]

    def take(
        self, wanted: Decimal, only: uuid.UUID | None = None, *, backwards: bool = False
    ) -> list[tuple[Piece, Decimal]]:
        taken: list[tuple[Piece, Decimal]] = []
        for slot in reversed(self.left) if backwards else self.left:
            if wanted <= 0:
                break
            if slot.room <= 0 or (only is not None and slot.piece.id != only):
                continue
            part = min(slot.room, wanted)
            slot.room -= part
            wanted -= part
            taken.append((slot.piece, part))
        return taken


def allocate(
    month: Collection[uuid.UUID],
    incomes: Sequence[Piece],
    taken: Sequence[Piece],
    expenses: Sequence[Piece],
    *,
    stored: Sequence[Piece],
    chosen: Mapping[uuid.UUID, uuid.UUID],
) -> list[Flow]:
    """As ligações do mês. `month`: os lançamentos dele; as listas podem trazer os meses
    vizinhos, que só contam quando uma escolha liga os dois. `incomes` já vem na ordem de
    gastar. A soma por origem e por destino é sempre a do mês."""
    purses = [_Purse(SourceKind.INCOME, incomes), _Purse(SourceKind.TAKEN, taken)]
    flows: list[Flow] = []
    open_: list[Piece] = []

    def add(
        purse: _Purse, source: Piece, target: TargetKind, piece: Piece, part: Decimal, *, by: bool
    ) -> None:
        here, there = source.id in month, piece.id in month
        if here and there:
            flows.append(
                Flow(
                    purse.kind,
                    source.id,
                    source.category_id,
                    target,
                    piece.id,
                    piece.category_id,
                    part,
                    by,
                )
            )
        elif there:  # a entrada é de outro mês: neste, é dinheiro que já estava na conta
            flows.append(
                Flow(
                    SourceKind.BEFORE,
                    source.id,
                    None,
                    target,
                    piece.id,
                    piece.category_id,
                    part,
                    by,
                )
            )
        elif here:  # paga um gasto de outro mês: neste, o dinheiro ficou na conta
            flows.append(
                Flow(
                    purse.kind,
                    source.id,
                    source.category_id,
                    TargetKind.LEFT,
                    piece.id,
                    None,
                    part,
                    by,
                )
            )

    for piece in expenses:
        need, wanted = piece.amount, chosen.get(piece.id)
        if wanted is not None:
            for purse in purses:
                for source, part in purse.take(need, wanted):
                    add(purse, source, TargetKind.EXPENSE, piece, part, by=True)
                    need -= part
        if need > 0 and piece.id in month:
            open_.append(replace(piece, amount=need))

    for purse in purses:  # daqui em diante, só o dinheiro deste mês
        purse.left = [slot for slot in purse.left if slot.piece.id in month]

    here_stored = [p for p in stored if p.id in month]
    for target, pieces, backwards in (
        (TargetKind.EXPENSE, open_, False),
        (TargetKind.STORED, here_stored, True),
    ):
        for piece in pieces:
            need = piece.amount
            for purse in purses:
                for source, part in purse.take(need, backwards=backwards):
                    add(purse, source, target, piece, part, by=False)
                    need -= part
            if need > 0:
                flows.append(
                    Flow(
                        SourceKind.BEFORE,
                        None,
                        None,
                        target,
                        piece.id,
                        piece.category_id,
                        need,
                    )
                )
    for purse in purses:
        flows += [
            Flow(purse.kind, source.id, source.category_id, TargetKind.LEFT, None, None, part)
            for source, part in purse.take(Decimal("Infinity"))
        ]
    return flows
