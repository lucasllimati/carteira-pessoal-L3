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
  Antes dos últimos 5 anos só há um fechamento por semana: a tolerância é maior.
- **Valor fora do padrão:** compra ou venda de valor muitas vezes maior que o das outras na
  mesma moeda (quantidade ou preço com zeros a mais). Não precisa de cotação.

- **Provento sem cotas** (ADR 0023): provento por cota cuja data com ficou sem posição
  depois de uma correção no ledger. Ele fica como estava; a pessoa decide.
- **Extrato que não bate:** provento do extrato com quantidade diferente da posição. Com
  a data com, compara com ela; sem ela (o extrato da B3 não traz), aceita a posição no
  pagamento ou 45 dias antes, para uma venda entre a data com e o pagamento não virar
  ruído.

Venda maior que a posição não chega aqui: o ledger recusa na hora de gravar.
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from statistics import median_low

from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Split,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio, positions_at, replay

# Acima disso (para mais ou para menos) o preço parece errado: digitação, preço do
# lote em vez do unitário, vírgula no lugar errado. Variação de um dia raramente passa.
OUTLIER_TOLERANCE = Decimal("0.25")
# Fechamento de até uma semana antes: o preço pode ter andado bem mais.
OLD_TOLERANCE = Decimal("0.60")
# Valor fora do padrão: tantas vezes o valor do meio (mediana), com histórico para comparar.
VALUE_TIMES = 50
MIN_TRADES_TO_COMPARE = 5
MAX_VALUE_OUTLIERS = 20
_CENT = Decimal("0.01")


class IssueKind(StrEnum):
    COST_PENDING = "cost_pending"
    ZERO_COST = "zero_cost"
    TICKER_CHANGE = "ticker_change"
    PRICE_OUTLIER = "price_outlier"
    VALUE_OUTLIER = "value_outlier"
    INCOME_WITHOUT_POSITION = "income_without_position"
    INCOME_QUANTITY_MISMATCH = "income_quantity_mismatch"


@dataclass(frozen=True, slots=True)
class Issue:
    kind: IssueKind
    ticker: str
    other: str | None = None  # troca de código: o código antigo
    trade_date: date | None = None  # preço ou valor fora da curva: o dia da negociação
    price: Money | None = None  # o preço lançado (no valor fora do padrão, o total)
    # O fechamento do dia, na escala do preço lançado (no valor fora do padrão, a mediana).
    close: Decimal | None = None
    deviation: Decimal | None = None  # % do preço lançado acima (+) ou abaixo do fechamento
    pay_date: date | None = None  # provento: pagamento
    ex_date: date | None = None  # provento: data com
    # Provento: a quantidade gravada (do extrato ou a última); valor fora do padrão: a do negócio.
    quantity: Decimal | None = None
    held: Decimal | None = None  # provento: a posição do ledger na data comparada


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


def value_outliers[K](trades: Sequence[tuple[K, Trade]]) -> list[tuple[K, Issue]]:
    """Negociações de valor muito acima do comum na moeda, da maior para a menor."""
    by_currency: dict[Currency, list[tuple[K, Trade]]] = {}
    for key, trade in trades:
        by_currency.setdefault(trade.unit_price.currency, []).append((key, trade))
    found: list[tuple[K, Issue]] = []
    for group in by_currency.values():
        if len(group) < MIN_TRADES_TO_COMPARE:
            continue
        usual = median_low(trade.gross_value.amount for _, trade in group)
        if usual <= 0:
            continue
        found += [
            (
                key,
                Issue(
                    IssueKind.VALUE_OUTLIER,
                    trade.ticker,
                    trade_date=trade.trade_date,
                    price=trade.gross_value,
                    close=usual.quantize(_CENT, ROUND_HALF_EVEN),
                    quantity=trade.quantity,
                ),
            )
            for key, trade in group
            if trade.gross_value.amount >= usual * VALUE_TIMES
        ]
    found.sort(key=lambda pair: pair[1].price.amount if pair[1].price else _CENT, reverse=True)
    return found[:MAX_VALUE_OUTLIERS]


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


# Sem a data com, a posição no pagamento ou tantos dias antes (FII: data com ~2 semanas antes).
_EX_DATE_WINDOW = timedelta(days=45)


@dataclass(frozen=True, slots=True)
class IncomeCheck:
    """O que a central precisa de um provento gravado."""

    id: uuid.UUID
    ticker: str
    pay_date: date
    ex_date: date | None
    quantity: Decimal | None
    per_share: bool  # lançado por cota (refeito pelo ledger)
    imported: bool  # veio do extrato


def income_issues(
    entries: Iterable[LedgerEntry], rows: Sequence[IncomeCheck]
) -> list[tuple[uuid.UUID, Issue]]:
    """Proventos por cota sem cotas na data com e do extrato com quantidade que não bate."""
    ledger = list(entries)
    wanted: list[tuple[IncomeCheck, list[date]]] = []
    for row in rows:
        if row.per_share and row.ex_date is not None:
            wanted.append((row, [row.ex_date]))
        elif row.imported and row.quantity is not None:
            days = [row.ex_date] if row.ex_date else [row.pay_date, row.pay_date - _EX_DATE_WINDOW]
            wanted.append((row, days))
    if not wanted:
        return []
    days = sorted({day for _, row_days in wanted for day in row_days})
    pictures = dict(zip(days, positions_at(ledger, days), strict=True))

    def held(ticker: str, day: date) -> Decimal:
        position = pictures[day].get(ticker)
        return position.quantity if position is not None else Decimal(0)

    found: list[tuple[uuid.UUID, Issue]] = []
    for row, row_days in wanted:
        first = held(row.ticker, row_days[0])
        if row.per_share:
            if first <= 0:
                kind = IssueKind.INCOME_WITHOUT_POSITION
                found.append((row.id, _income_issue(kind, row, first)))
        elif all(held(row.ticker, day) != row.quantity for day in row_days):
            kind = IssueKind.INCOME_QUANTITY_MISMATCH
            found.append((row.id, _income_issue(kind, row, first)))
    return found


def _income_issue(kind: IssueKind, row: IncomeCheck, held: Decimal) -> Issue:
    return Issue(
        kind,
        row.ticker,
        pay_date=row.pay_date,
        ex_date=row.ex_date,
        quantity=row.quantity,
        held=held,
    )
