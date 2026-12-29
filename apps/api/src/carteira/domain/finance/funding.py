"""De onde saiu o dinheiro de cada gasto do mês. Regra pura, sem banco.

Primeiro valem as escolhas da pessoa, num gasto ou no que foi guardado. Depois, os palpites: o
resgate do valor da compra pagou a compra. O resto vai por ordem: os gastos por data, pagos
pelos resgates do mês (quem tira da caixinha tira para gastar), depois pela primeira entrada
que ainda tem dinheiro e, por fim, pelo que a pessoa já tinha. O que foi guardado sai da última
entrada da ordem. A ordem das datas dentro do mês não importa: o salário do dia 30 paga o
mercado do dia 5.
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


class SourceGroup(StrEnum):
    """O tipo de uma entrada que pode pagar um gasto, na ordem em que a tela mostra."""

    MAIN = "main"  # salário e pró-labore
    PROFIT = "profit"  # lucros da empresa
    TAKEN = "taken"  # resgates
    OTHER = "other"
    YIELD = "yield"  # rendimentos: em geral, a pessoa reinveste


# Devolução paga antes de tudo; salário depois; lucros da empresa completam; o rendimento, que
# costuma ser reinvestido, só entra quando falta todo o resto.
_FIRST = re.compile(r"\b(reembols|devol|dividas? recebida)")
_WAGE = re.compile(r"\b(salario|pro.?labore|ferias)")
_PROFIT = re.compile(r"\blucro")
_YIELD = re.compile(r"\b(rendimento|dividendo|provento|juros)")


def income_group(name: str | None) -> SourceGroup:
    """O tipo da renda, pelo nome da categoria."""
    text = normalize(name or "").lower()
    groups = (
        (_FIRST, SourceGroup.OTHER),
        (_PROFIT, SourceGroup.PROFIT),
        (_WAGE, SourceGroup.MAIN),
        (_YIELD, SourceGroup.YIELD),
    )
    return next((group for pattern, group in groups if pattern.search(text)), SourceGroup.OTHER)


def default_rank(name: str | None) -> int:
    """A ordem de quem não mexeu nela, pelo nome da categoria (nulo = sem categoria)."""
    if name is None:
        return 3
    if _FIRST.search(normalize(name).lower()):
        return 0
    ranks = {SourceGroup.MAIN: 1, SourceGroup.PROFIT: 4, SourceGroup.YIELD: 5}
    return ranks.get(income_group(name), 2)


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


def _link(
    month: Collection[uuid.UUID],
    kind: SourceKind,
    source: Piece,
    target: TargetKind,
    piece: Piece,
    *,
    part: Decimal,
    by: bool,
) -> Flow | None:
    """A ligação vista deste mês; nula quando os dois lados são de outro."""
    if piece.id not in month:
        if source.id not in month:
            return None
        # Paga um gasto de outro mês: neste, o dinheiro ficou na conta.
        left = TargetKind.LEFT
        return Flow(kind, source.id, source.category_id, left, piece.id, None, part, by)
    if source.id not in month:  # a entrada é de outro mês: aqui, já estava na conta
        before = SourceKind.BEFORE
        return Flow(before, source.id, None, target, piece.id, piece.category_id, part, by)
    return Flow(kind, source.id, source.category_id, target, piece.id, piece.category_id, part, by)


def allocate(
    month: Collection[uuid.UUID],
    incomes: Sequence[Piece],
    taken: Sequence[Piece],
    expenses: Sequence[Piece],
    *,
    stored: Sequence[Piece],
    chosen: Mapping[uuid.UUID, uuid.UUID],
    hinted: Mapping[uuid.UUID, uuid.UUID] | None = None,
) -> list[Flow]:
    """As ligações do mês. `month`: os lançamentos dele; as listas podem trazer os meses
    vizinhos, que só contam quando uma escolha liga os dois. `incomes` já vem na ordem de
    gastar. `hinted`: o palpite do app, que só vale depois das escolhas. A soma por origem e
    por destino é sempre a do mês."""
    income, back = _Purse(SourceKind.INCOME, incomes), _Purse(SourceKind.TAKEN, taken)
    flows: list[Flow] = []

    def settle(
        target: TargetKind,
        pieces: Sequence[Piece],
        purses: Sequence[_Purse],
        *,
        picks: Mapping[uuid.UUID, uuid.UUID] | None = None,
        by: bool = False,
        backwards: bool = False,
    ) -> list[Piece]:
        """Paga o que der e devolve o que faltou. Com `picks`, só com a origem de cada um."""
        rest = []
        for piece in pieces:
            need = piece.amount
            for purse in purses if picks is None or piece.id in picks else ():
                only = picks[piece.id] if picks is not None else None
                for source, part in purse.take(need, only, backwards=backwards):
                    need -= part
                    flow = _link(month, purse.kind, source, target, piece, part=part, by=by)
                    if flow is not None:
                        flows.append(flow)
            if need > 0:
                rest.append(replace(piece, amount=need))
        return rest

    spend, keep = TargetKind.EXPENSE, TargetKind.STORED
    for picks, by in ((chosen, True), (hinted or {}, False)):
        expenses = settle(spend, expenses, (back, income), picks=picks, by=by)
        stored = settle(keep, stored, (income, back), picks=picks, by=by)

    for purse in (income, back):  # daqui em diante, só o dinheiro deste mês
        purse.left = [slot for slot in purse.left if slot.piece.id in month]
    expenses = settle(spend, [p for p in expenses if p.id in month], (back, income))
    stored = settle(keep, [p for p in stored if p.id in month], (income, back), backwards=True)
    flows += [
        Flow(SourceKind.BEFORE, None, None, target, piece.id, piece.category_id, piece.amount)
        for target, rest in ((spend, expenses), (keep, stored))
        for piece in rest
    ]
    for purse in (income, back):
        flows += [
            Flow(purse.kind, source.id, source.category_id, TargetKind.LEFT, None, None, part)
            for source, part in purse.take(Decimal("Infinity"))
        ]
    return flows
