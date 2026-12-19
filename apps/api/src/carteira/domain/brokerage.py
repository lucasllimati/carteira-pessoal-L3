"""Nota de corretagem: as operações, o rateio dos custos e o casamento com o que já está
nos lançamentos (a B3 traz o negócio sem as taxas; a nota traz as taxas; ADR 0002).

- **Rateio:** as despesas destacadas na nota (corretagem, emolumentos etc.) entram no
  custo da compra e saem do valor da venda (Perguntão IRPF 2026, pergunta 708; Lei
  8.383/1991, art. 27; RIR/2018, art. 841, § 2º; IN RFB 1.585/2015, art. 56, § 3º),
  repartidas pelo valor de cada operação (caso `custos-001`). O IRRF não é despesa.
  Nenhuma fonte define os centavos (dúvida 16): os que sobram vão para as maiores
  frações, na ordem da nota, e a soma fecha.
- **Casamento:** mesmo tipo, quantidade e preço (até 1 centavo), na data que o lançamento
  representa: o pregão, ou a liquidação quando veio do extrato de Movimentação (ADR 0004).
  Sem nada no dia exato, vale um lançamento até `NEAR_DAYS` dias antes ou depois (feriado,
  extrato com outro dia; ADR 0028): casa sozinho só quando a nota traz o código; sem o
  código, a pessoa confirma.
  A nota de ações não traz o código; quando traz (FII), ele decide. Na dúvida, a pessoa
  escolhe. Há teto de lançamentos iguais num dia, para uma nota não custar sem limite.
"""

from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_UP, Decimal, localcontext
from enum import StrEnum
from operator import itemgetter

from carteira.domain.errors import DomainError
from carteira.domain.ledger import TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.tax.rules import WITHHOLDING_RATE, in_force, monthly_rules_cover

MAX_SAME = 1000  # lançamentos do mesmo lado, quantidade e preço num dia
MAX_OFFERED = 50  # candidatos mostrados numa linha ambígua
NEAR_DAYS = 5  # folga, em dias corridos, quando nada casa no dia exato
_CENT = Decimal("0.01")
_ZERO = Decimal(0)


class TooManyAlikeError(DomainError):
    """Lançamentos iguais demais num dia para casar com a nota."""


@dataclass(frozen=True, slots=True)
class NoteTrade:
    side: TradeSide
    ticker: str | None  # a nota de ações só traz o nome da empresa
    title: str  # "Especificação do título", como na nota
    quantity: Decimal
    price: Decimal
    value: Decimal


@dataclass(frozen=True, slots=True)
class BrokerageNote:
    number: str
    trade_date: date
    settlement_date: date
    trades: tuple[NoteTrade, ...]
    costs: Decimal  # despesas destacadas na nota, o que se reparte (sem o IRRF)
    withheld: Decimal  # IRRF informado na nota
    # O "Líquido para" confirma o IRRF impresso (saiu do dinheiro, ou a nota diz zero): só
    # assim ele vale como imposto retido (caso irrf-007).
    withheld_retained: bool = False


def withholding_within_law(withheld: Decimal, trades: Sequence[NoteTrade], day: date) -> bool:
    """O IRRF impresso cabe no que a lei manda reter das vendas da nota (0,005%, Lei
    11.033/2004, art. 2º, § 1º), com um centavo de folga para o arredondamento da
    corretora. Sem regra para a data, não cabe."""
    if not monthly_rules_cover(day):
        return False
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        sold = sum((t.value for t in trades if t.side is TradeSide.SELL), _ZERO)
        ceiling = (sold * in_force(WITHHOLDING_RATE, day)).quantize(_CENT, ROUND_UP) + _CENT
    return withheld <= ceiling


def apportion_withholding(note: BrokerageNote) -> list[Decimal | None]:
    """O IRRF da nota repartido entre as vendas dela, pelo valor, fechando no centavo
    (caso irrf-006), na ordem das linhas. Compra não leva; sem a confirmação do líquido,
    nenhuma venda leva valor e o imposto segue estimado."""
    if not note.withheld_retained:
        return [None] * len(note.trades)
    sales = [i for i, trade in enumerate(note.trades) if trade.side is TradeSide.SELL]
    shares = apportion([note.trades[i] for i in sales], note.withheld)
    found = dict(zip(sales, shares, strict=True))
    return [found.get(index) for index in range(len(note.trades))]


@dataclass(frozen=True, slots=True)
class Known:
    """Lançamento já salvo, candidato a casar com uma linha da nota."""

    key: str
    day: date
    ticker: str
    side: TradeSide
    quantity: Decimal
    price: Decimal
    settled: bool  # `day` é a liquidação (extrato de Movimentação), não o pregão


class MatchStatus(StrEnum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"  # mais de um lançamento possível
    MISSING = "missing"


class MissingReason(StrEnum):
    """Por que uma linha ficou sem lançamento, para a tela dizer o que fazer."""

    NO_TRADES = "no_trades"  # nenhum negócio livre na carteira nos dias da nota
    NO_ASSET = "no_asset"  # há negócios nesses dias, mas nenhum deste ativo e lado
    DIFFERENT = "different"  # há deste ativo e lado, com quantidade ou preço diferente
    TAKEN = "taken"  # o que servia já ficou com outra linha


@dataclass(frozen=True, slots=True)
class Match:
    status: MatchStatus
    keys: tuple[str, ...] = ()  # o casado, ou os candidatos
    reason: MissingReason | None = None
    near: bool = False  # casou (ou oferece) lançamento fora do dia exato  # só quando falta


def apportion(trades: Sequence[NoteTrade], costs: Decimal) -> list[Decimal]:
    """A parte dos custos de cada operação, pelo valor, fechando no centavo."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total = sum((t.value for t in trades), _ZERO)
        if total <= 0:
            return [_ZERO.quantize(_CENT) for _ in trades]
        exact = [costs * t.value / total for t in trades]
        shares = [e.quantize(_CENT, rounding=ROUND_DOWN) for e in exact]
        left = int(((costs - sum(shares, _ZERO)) / _CENT).to_integral_value(ROUND_HALF_EVEN))
        order = sorted(range(len(trades)), key=lambda i: (shares[i] - exact[i], i))
        for index in order[:left]:
            shares[index] += _CENT
    return shares


type _Bucket = list[tuple[Decimal, int, Known]]  # preço, posição de chegada, lançamento
type _Index = dict[tuple[TradeSide, Decimal], _Bucket]


def _index(
    known: Sequence[Known], trade_date: date, settlement_date: date, *, near: bool = False
) -> _Index:
    """Os lançamentos nas datas da nota (ou, com `near`, até `NEAR_DAYS` dias delas, fora do
    dia exato), por lado e quantidade, em ordem de preço."""
    found: _Index = {}
    for position, item in enumerate(known):
        gap = abs((item.day - (settlement_date if item.settled else trade_date)).days)
        if (0 < gap <= NEAR_DAYS) if near else gap == 0:
            found.setdefault((item.side, item.quantity), []).append((item.price, position, item))
    for bucket in found.values():
        bucket.sort(key=itemgetter(0, 1))
    return found


def _options(line: NoteTrade, index: _Index, used: set[str]) -> list[Known]:
    """Os lançamentos livres que servem à linha, na ordem em que chegaram."""
    bucket = index.get((line.side, line.quantity), [])
    low = bisect_left(bucket, line.price - _CENT, key=itemgetter(0))
    high = bisect_right(bucket, line.price + _CENT, key=itemgetter(0))
    if high - low > MAX_SAME:
        raise TooManyAlikeError(
            "Há lançamentos iguais demais num mesmo dia para casar com a nota. "
            "Confira em Compras e vendas se há repetidos."
        )
    return [
        item
        for _, _, item in sorted(bucket[low:high], key=itemgetter(1))
        if item.key not in used and (line.ticker is None or item.ticker == line.ticker)
    ]


def _added_up(lines: Sequence[NoteTrade]) -> NoteTrade:
    """Linhas do mesmo título e lado como um negócio só, ao preço médio."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        quantity = sum((t.quantity for t in lines), _ZERO)
        value = sum((t.value for t in lines), _ZERO)
        price = value / quantity
    first = lines[0]
    return NoteTrade(first.side, first.ticker, first.title, quantity, price, value)


type _Lookup = tuple[_Index, _Index]  # o dia exato e a folga


def _choose(line: NoteTrade, lookup: _Lookup, used: set[str]) -> tuple[list[Known], bool]:
    """Os candidatos do dia exato; sem nenhum, os da folga (e `True`)."""
    exact = _options(line, lookup[0], used)
    if exact:
        return exact, False
    return _options(line, lookup[1], used), True


def _one_to_one(lines: Sequence[NoteTrade], lookup: _Lookup, taken: Collection[str]) -> list[Match]:
    used: set[str] = set(taken)
    found: list[Match] = []
    same = Counter(lines)
    for line in lines:
        options, near = _choose(line, lookup, used)
        # Linhas iguais e a mesma quantidade de lançamentos iguais: tanto faz qual é qual.
        sure = len(options) == 1 or (same[line] >= len(options) and _alike(options))
        # Fora do dia exato, só o código da nota garante que é o mesmo ativo.
        if options and sure and (not near or line.ticker is not None):
            used.add(options[0].key)
            found.append(Match(MatchStatus.MATCHED, (options[0].key,), near=near))
        elif options:
            offered = tuple(k.key for k in options[:MAX_OFFERED])
            found.append(Match(MatchStatus.AMBIGUOUS, offered, near=near))
        else:
            found.append(Match(MatchStatus.MISSING))
    return found


def _alike(options: Sequence[Known]) -> bool:
    return len({(k.day, k.ticker) for k in options}) == 1


def match_trades(
    lines: Sequence[NoteTrade],
    known: Sequence[Known],
    trade_date: date,
    settlement_date: date,
    taken: Collection[str] = (),
) -> list[Match]:
    """O lançamento de cada linha da nota. O que não casou sozinho é tentado somado às
    outras linhas do mesmo título e lado (o extrato da B3 pode juntá-las). `taken`: os
    lançamentos já com outra nota; não casam, mas explicam o motivo de faltar."""
    lookup = (
        _index(known, trade_date, settlement_date),
        _index(known, trade_date, settlement_date, near=True),
    )
    found = _one_to_one(lines, lookup, taken)
    used = set(taken) | {m.keys[0] for m in found if m.status is MatchStatus.MATCHED}
    groups: dict[tuple[TradeSide, str], list[int]] = {}
    for index, (line, match) in enumerate(zip(lines, found, strict=True)):
        if match.status is MatchStatus.MISSING:
            groups.setdefault((line.side, line.title), []).append(index)
    for indexes in groups.values():
        if len(indexes) == 1:
            continue
        total = _added_up([lines[i] for i in indexes])
        options, near = _choose(total, lookup, used)
        if len(options) == 1 and (not near or total.ticker is not None):
            used.add(options[0].key)
            for i in indexes:
                found[i] = Match(MatchStatus.MATCHED, (options[0].key,), near=near)
    return [
        Match(m.status, m.keys, _reason(line, lookup, used))
        if m.status is MatchStatus.MISSING
        else m
        for line, m in zip(lines, found, strict=True)
    ]


def _reason(line: NoteTrade, lookup: _Lookup, used: set[str]) -> MissingReason:
    on_days = [item for index in lookup for bucket in index.values() for _, _, item in bucket]
    if not on_days:
        return MissingReason.NO_TRADES
    same = [
        item
        for item in on_days
        if item.side is line.side and (line.ticker is None or item.ticker == line.ticker)
    ]
    if not same:
        return MissingReason.NO_ASSET
    fits = [
        item
        for item in same
        if item.quantity == line.quantity and abs(item.price - line.price) <= _CENT
    ]
    if fits and all(item.key in used for item in fits):
        return MissingReason.TAKEN
    return MissingReason.DIFFERENT


def earlier_picks(found: Sequence[Match], applied: Collection[str]) -> list[str | None]:
    """Numa nota lida de novo, o lançamento que cada linha ambígua recebeu antes: sem isso,
    aplicar outra vez tiraria a taxa que a pessoa já tinha escolhido."""
    free = set(applied) - {m.keys[0] for m in found if m.status is MatchStatus.MATCHED}
    picks: list[str | None] = []
    for match in found:
        options = match.keys if match.status is MatchStatus.AMBIGUOUS else ()
        pick = next((key for key in options if key in free), None)
        free.discard(pick or "")
        picks.append(pick)
    return picks
