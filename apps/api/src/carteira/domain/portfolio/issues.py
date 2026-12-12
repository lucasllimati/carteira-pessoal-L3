"""Inconsistências da carteira: o que deixa o preço médio ou o resultado errado.

- **Custo a informar:** bonificação ou subscrição sem o custo (a B3 não traz o valor).
- **Custo zero:** posição aberta que não custou nada (lançamento com preço zero).
- **Troca de código:** um código novo aparece sem custo com a mesma quantidade e o mesmo
  final (3, 4, 11...) de um código antigo que parou de se mexer (ex.: TRPL4 → ISAE4);
  com mais de um candidato, não sugere nenhum. Junta-se o histórico com a
  troca de código (ADR 0013); até lá o novo fica com custo zero e o antigo nunca some.
- **Preço fora da curva:** negociação com preço muito longe do fechamento público do
  dia. O fechamento do provedor vem ajustado pelos desdobramentos e grupamentos
  posteriores; o preço lançado é o da época, então é dividido pelo mesmo fator.

Venda maior que a posição não chega aqui: o ledger recusa na hora de gravar.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum

from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Split,
    Trade,
    TradeSide,
)
from carteira.domain.money import Money
from carteira.domain.portfolio.position import build_portfolio, replay

# Acima disso (para mais ou para menos) o preço parece errado: digitação, preço do
# lote em vez do unitário, vírgula no lugar errado. Variação de um dia raramente passa.
OUTLIER_TOLERANCE = Decimal("0.25")
_CENT = Decimal("0.01")


class IssueKind(StrEnum):
    COST_PENDING = "cost_pending"
    ZERO_COST = "zero_cost"
    TICKER_CHANGE = "ticker_change"
    PRICE_OUTLIER = "price_outlier"


@dataclass(frozen=True, slots=True)
class Issue:
    kind: IssueKind
    ticker: str
    other: str | None = None  # troca de código: o código antigo
    trade_date: date | None = None  # preço fora da curva: o dia da negociação
    price: Money | None = None  # o preço lançado
    close: Decimal | None = None  # o fechamento do dia, na escala do preço lançado
    deviation: Decimal | None = None  # % do preço lançado acima (+) ou abaixo do fechamento


def position_issues(entries: Iterable[LedgerEntry]) -> list[Issue]:
    """Custo a informar, custo zero e troca de código das posições abertas, por código."""
    ledger = list(entries)
    positions = build_portfolio(ledger).positions
    first: dict[str, date] = {}
    last: dict[str, date] = {}
    for entry in ledger:
        day = _day(entry)
        first[entry.ticker] = min(first.get(entry.ticker, day), day)
        last[entry.ticker] = max(last.get(entry.ticker, day), day)
    issues: list[Issue] = []
    for ticker in sorted(positions):
        position = positions[ticker]
        free = position.cost_pending or position.total_cost.amount == 0
        if not free:
            continue
        candidates = [
            other.ticker
            for other in positions.values()
            if other.ticker != ticker
            and other.quantity == position.quantity
            and other.total_cost.currency is position.total_cost.currency
            and other.total_cost.amount > 0
            and last[other.ticker] < first[ticker]
            and _share_kind(other.ticker) == _share_kind(ticker)
        ]
        # Mais de um parecido: não chuta (juntar o errado mistura dois ativos).
        old = candidates[0] if len(candidates) == 1 else None
        if old is not None:
            issues.append(Issue(IssueKind.TICKER_CHANGE, ticker, other=old))
        elif position.cost_pending:
            issues.append(Issue(IssueKind.COST_PENDING, ticker))
        else:
            issues.append(Issue(IssueKind.ZERO_COST, ticker))
    return issues


def scale_changes(entries: Iterable[LedgerEntry]) -> dict[str, list[tuple[date, Decimal]]]:
    """Por código, cada desdobramento ou grupamento: o dia e quantas ações viraram uma."""
    ledger = list(entries)
    changes: dict[str, list[tuple[date, Decimal]]] = {}
    for ticker in {entry.ticker for entry in ledger if _changes_scale(entry)}:
        quantity = Decimal(0)
        for step in replay(entry for entry in ledger if entry.ticker == ticker):
            after = _quantity_after(step.entry, quantity)
            if _changes_scale(step.entry) and quantity > 0:
                changes.setdefault(ticker, []).append((_day(step.entry), after / quantity))
            quantity = after
    return changes


def split_factor(entries: Iterable[LedgerEntry], ticker: str, day: date) -> Decimal:
    """Quantas ações de hoje equivalem a uma ação de `day`: o produto das proporções dos
    desdobramentos e grupamentos de `ticker` depois de `day`."""
    return _factor(scale_changes(entries).get(ticker, []), day)


def _factor(changes: Iterable[tuple[date, Decimal]], day: date) -> Decimal:
    factor = Decimal(1)
    for when, ratio in changes:
        if when > day:
            factor *= ratio
    return factor


def price_outliers[K](
    trades: Sequence[tuple[K, Trade]],
    closes: Mapping[str, Mapping[date, Decimal]],
    *,
    entries: Sequence[LedgerEntry],
    tolerance: Decimal = OUTLIER_TOLERANCE,
) -> list[tuple[K, Issue]]:
    """Negociações com preço longe do fechamento do dia (sem fechamento, nada a dizer)."""
    changes = scale_changes(entries)
    found: list[tuple[K, Issue]] = []
    for key, trade in trades:
        close = closes.get(trade.ticker, {}).get(trade.trade_date)
        if close is None or close <= 0 or trade.unit_price.amount <= 0:
            continue
        # O fechamento ajustado de hoje vezes o fator volta para a escala da época.
        then = close * _factor(changes.get(trade.ticker, []), trade.trade_date)
        if then <= 0:
            continue
        ratio = trade.unit_price.amount / then - 1
        if abs(ratio) <= tolerance:
            continue
        found.append(
            (
                key,
                Issue(
                    IssueKind.PRICE_OUTLIER,
                    trade.ticker,
                    trade_date=trade.trade_date,
                    price=trade.unit_price,
                    close=then.quantize(_CENT, ROUND_HALF_EVEN),
                    deviation=(ratio * 100).quantize(_CENT, ROUND_HALF_EVEN),
                ),
            )
        )
    return found


def _share_kind(ticker: str) -> str:
    """O final numérico do código (3 ON, 4 PN, 11 unit ou FII): não muda na troca."""
    return ticker[len(ticker.rstrip("0123456789")) :]


def _day(entry: LedgerEntry) -> date:
    match entry:
        case Trade():
            return entry.trade_date
        case Split():
            return entry.ex_date
        case CorporateEvent():
            return entry.event_date


def _changes_scale(entry: LedgerEntry) -> bool:
    return isinstance(entry, Split) or (
        isinstance(entry, CorporateEvent)
        and entry.kind in {CorporateEventKind.SPLIT, CorporateEventKind.REVERSE_SPLIT}
    )


def _quantity_after(entry: LedgerEntry, quantity: Decimal) -> Decimal:
    match entry:
        case Trade():
            return (
                quantity + entry.quantity
                if entry.side is TradeSide.BUY
                else quantity - entry.quantity
            )
        case Split():
            return quantity * entry.to_quantity / entry.from_quantity
        case CorporateEvent():
            if entry.kind is CorporateEventKind.REVERSE_SPLIT:
                return entry.quantity
            return quantity + entry.quantity
