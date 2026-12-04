"""Nota de corretagem: as operações, o rateio dos custos e o casamento com o que já está
nos lançamentos (a B3 traz o negócio sem as taxas; a nota traz as taxas; ADR 0002).

- **Rateio:** os custos da nota com fonte (corretagem, emolumentos, liquidação; as
  outras taxas ficam à parte, dúvida 22) entram no custo da
  compra e saem do valor da venda, repartidos pelo valor de cada operação (Perguntão IRPF
  2026, pergunta 708; IN RFB 1.585/2015, art. 56, §§ 3º e 4º; caso `custos-001`). O IRRF
  não é custo. Nenhuma fonte define os centavos (dúvida 16): os que sobram vão para as
  maiores frações, na ordem da nota, e a soma fecha.
- **Casamento:** mesmo tipo, quantidade e preço (até 1 centavo), na data do pregão ou na
  da liquidação (o extrato de Movimentação usa a liquidação, ADR 0004). A nota de ações
  não traz o código; quando traz (FII), ele decide. Na dúvida, a pessoa escolhe.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.ledger import TradeSide
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_CENT = Decimal("0.01")
_ZERO = Decimal(0)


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
    costs: Decimal  # corretagem, emolumentos e liquidação: o que se reparte
    other_costs: Decimal  # as demais taxas da nota, fora do custo até a dúvida 22
    withheld: Decimal  # IRRF informado na nota


@dataclass(frozen=True, slots=True)
class Known:
    """Lançamento já salvo, candidato a casar com uma linha da nota."""

    key: str
    day: date
    ticker: str
    side: TradeSide
    quantity: Decimal
    price: Decimal


class MatchStatus(StrEnum):
    MATCHED = "matched"
    AMBIGUOUS = "ambiguous"  # mais de um lançamento possível
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class Match:
    status: MatchStatus
    keys: tuple[str, ...] = ()  # o casado, ou os candidatos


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


def _fits(line: NoteTrade, item: Known, days: tuple[date, date]) -> bool:
    return (
        item.side is line.side
        and item.day in days
        and item.quantity == line.quantity
        and abs(item.price - line.price) <= _CENT
        and (line.ticker is None or item.ticker == line.ticker)
    )


def _added_up(lines: Sequence[NoteTrade]) -> NoteTrade:
    """Linhas do mesmo título e lado como um negócio só, ao preço médio."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        quantity = sum((t.quantity for t in lines), _ZERO)
        value = sum((t.value for t in lines), _ZERO)
        price = value / quantity
    first = lines[0]
    return NoteTrade(first.side, first.ticker, first.title, quantity, price, value)


def _one_to_one(
    lines: Sequence[NoteTrade], known: Sequence[Known], days: tuple[date, date]
) -> list[Match]:
    used: set[str] = set()
    found: list[Match] = []
    for line in lines:
        options = [k for k in known if k.key not in used and _fits(line, k, days)]
        same = sum(1 for other in lines if other == line)
        # Linhas iguais e a mesma quantidade de lançamentos iguais: tanto faz qual é qual.
        if options and (len(options) == 1 or (same >= len(options) and _alike(options))):
            used.add(options[0].key)
            found.append(Match(MatchStatus.MATCHED, (options[0].key,)))
        elif options:
            found.append(Match(MatchStatus.AMBIGUOUS, tuple(k.key for k in options)))
        else:
            found.append(Match(MatchStatus.MISSING))
    return found


def _alike(options: Sequence[Known]) -> bool:
    return len({(k.day, k.ticker) for k in options}) == 1


def match_trades(
    lines: Sequence[NoteTrade], known: Sequence[Known], trade_date: date, settlement_date: date
) -> list[Match]:
    """O lançamento de cada linha da nota. O que não casou sozinho é tentado somado às
    outras linhas do mesmo título e lado (o extrato da B3 pode juntá-las)."""
    days = (trade_date, settlement_date)
    found = _one_to_one(lines, known, days)
    used = {m.keys[0] for m in found if m.status is MatchStatus.MATCHED}
    groups: dict[tuple[TradeSide, str], list[int]] = {}
    for index, (line, match) in enumerate(zip(lines, found, strict=True)):
        if match.status is MatchStatus.MISSING:
            groups.setdefault((line.side, line.title), []).append(index)
    for indexes in groups.values():
        if len(indexes) == 1:
            continue
        total = _added_up([lines[i] for i in indexes])
        options = [k for k in known if k.key not in used and _fits(total, k, days)]
        if len(options) == 1:
            used.add(options[0].key)
            for i in indexes:
                found[i] = Match(MatchStatus.MATCHED, (options[0].key,))
    return found
