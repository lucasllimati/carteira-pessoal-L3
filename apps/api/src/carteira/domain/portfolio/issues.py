"""Inconsistências da carteira: o que deixa o preço médio ou o resultado errado.

- **Custo a informar:** bonificação ou subscrição sem o custo (a B3 não traz o valor).
- **Custo zero:** posição aberta que não custou nada (lançamento com preço zero).
- **Troca de código:** um código novo aparece sem custo com a mesma quantidade e o mesmo
  final (3, 4, 11...) de um código antigo que parou de se mexer (ex.: TRPL4 → ISAE4);
  com mais de um candidato, não sugere nenhum. Junta-se o histórico com a
  troca de código (ADR 0013); até lá o novo fica com custo zero e o antigo nunca some.
- **Preço fora da curva:** negociação com preço muito longe do fechamento público do
  dia. Os dois são os da época: o histórico já é gravado sem o ajuste de desdobramento
  (`market_data/yahoo_history.py`), então nenhum fator entra aqui.
  Antes dos últimos 5 anos vale o último fechamento até 10 dias antes, com tolerância maior.
- **Valor fora do padrão:** compra ou venda de valor muitas vezes maior que o das outras na
  mesma moeda (quantidade ou preço com zeros a mais). Não precisa de cotação.

- **Provento sem cotas** (ADR 0023): provento por cota cuja data com ficou sem posição
  depois de uma correção no ledger. Ele fica como estava; a pessoa decide.
- **Extrato que não bate:** provento do extrato com quantidade diferente da posição. Com
  a data com, compara com ela; sem ela (o extrato da B3 não traz), aceita qualquer
  posição dos 45 dias até o pagamento (no começo, depois de cada lançamento do ativo e no
  pagamento), para uma compra ou venda entre a data com e o pagamento não virar ruído.
  Num papel da B3, a fração de uma bonificação fora de um dos lados (52 e 52,1) não conta.
  Direito ou recibo de subscrição sem nenhum movimento guardado (o extrato não trouxe) não
  vira aviso: o próprio pagamento mostra que a pessoa o tinha, e ele fica fora do ledger.
- **Venda maior que a posição:** a que a pessoa aceitou lançar para corrigir depois
  (`Trade.accepts_shortfall`) e ainda não fecha. As outras o ledger recusa ao gravar.
- **Saiu e voltou:** venda seguida, em até um ano, de compra do mesmo ativo com a mesma
  quantidade e o mesmo preço, as duas do arquivo. Costuma ser empréstimo de ações que o
  extrato mostra como "Transferência - Liquidação". Só a pessoa sabe: nada muda sem ela.
"""

import uuid
from bisect import bisect_right
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from statistics import median_low

from carteira.domain.asset_group import code_parts, is_rights_code
from carteira.domain.ledger import (
    CorporateEvent,
    LedgerEntry,
    Split,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import build_portfolio, quantities_at, replay
from carteira.domain.portfolio.rights import Conversion, RightsMove, rights_held_at

# Acima disso (para mais ou para menos) o preço parece errado: digitação, preço do
# lote em vez do unitário, vírgula no lugar errado. Variação de um dia raramente passa.
OUTLIER_TOLERANCE = Decimal("0.25")
# Fechamento de até 10 dias antes: o preço pode ter andado bem mais.
OLD_TOLERANCE = Decimal("0.60")
# Valor fora do padrão: tantas vezes o valor do meio (mediana), com histórico para comparar.
VALUE_TIMES = 50
MIN_TRADES_TO_COMPARE = 5
MAX_VALUE_OUTLIERS = 20
ROUND_TRIP_WINDOW = timedelta(days=365)
_CENT = Decimal("0.01")


class IssueKind(StrEnum):
    COST_PENDING = "cost_pending"
    ZERO_COST = "zero_cost"
    TICKER_CHANGE = "ticker_change"
    SALE_SHORTFALL = "sale_shortfall"
    PRICE_OUTLIER = "price_outlier"
    VALUE_OUTLIER = "value_outlier"
    ROUND_TRIP = "round_trip"
    LOAN_RETURN = "loan_return"
    INCOME_WITHOUT_POSITION = "income_without_position"
    INCOME_QUANTITY_MISMATCH = "income_quantity_mismatch"


# Avisos que a pessoa pode confirmar ("está certo assim"): os que apontam uma negociação ou
# um provento. Custo a informar, custo zero, troca de código e venda maior que a posição se
# resolvem lançando o que falta.
CONFIRMABLE = frozenset(
    {
        IssueKind.PRICE_OUTLIER,
        IssueKind.VALUE_OUTLIER,
        IssueKind.ROUND_TRIP,
        IssueKind.LOAN_RETURN,
        IssueKind.INCOME_WITHOUT_POSITION,
        IssueKind.INCOME_QUANTITY_MISMATCH,
    }
)


@dataclass(frozen=True, slots=True)
class Issue:
    kind: IssueKind
    ticker: str
    other: str | None = None  # troca de código: o código antigo
    trade_date: date | None = None  # preço ou valor fora da curva: o dia da negociação
    price: Money | None = None  # o preço lançado (no valor fora do padrão, o total)
    # O fechamento do dia (no valor fora do padrão, a mediana).
    close: Decimal | None = None
    deviation: Decimal | None = None  # % do preço lançado acima (+) ou abaixo do fechamento
    pay_date: date | None = None  # provento: pagamento
    ex_date: date | None = None  # provento: data com
    # Provento: a quantidade gravada (do extrato ou a última); valor fora do padrão e venda
    # maior que a posição: a do negócio.
    quantity: Decimal | None = None
    # Provento: a posição do ledger na data comparada; venda maior: o que havia para vender.
    held: Decimal | None = None
    back_on: date | None = None  # saiu e voltou: o dia da compra
    out_on: date | None = None  # volta de empréstimo: o dia em que as ações saíram sem preço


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


def sale_shortfalls[K](
    trades: Sequence[tuple[K, Trade]], events: Iterable[LedgerEntry]
) -> list[tuple[K, Issue]]:
    """Vendas aceitas maiores que a posição e que ainda não fecham, com o que havia no dia.

    `trades` na ordem do ledger; `events`, os eventos corporativos dos mesmos ativos."""
    tickers = {trade.ticker for _, trade in trades if trade.accepts_shortfall}
    if not tickers:
        return []
    mine = [(key, trade) for key, trade in trades if trade.ticker in tickers]
    keys = {id(trade): key for key, trade in mine}
    entries = [*(trade for _, trade in mine), *(e for e in events if e.ticker in tickers)]
    found: list[tuple[K, Issue]] = []
    for step in replay(entries):
        missing = sum((sale.shortfall for sale in step.sales), Decimal(0))
        trade = step.entry
        if missing <= 0 or not isinstance(trade, Trade):
            continue
        issue = Issue(
            IssueKind.SALE_SHORTFALL,
            trade.ticker,
            trade_date=trade.trade_date,
            price=trade.unit_price,
            quantity=trade.quantity,
            held=trade.quantity - missing,
        )
        found.append((keys[id(trade)], issue))
    return found


def price_outliers[K](
    trades: Sequence[tuple[K, Trade]],
    closes: Mapping[str, Mapping[date, Decimal]],
    *,
    tolerance: Decimal = OUTLIER_TOLERANCE,
) -> list[tuple[K, Issue]]:
    """Negociações com preço longe do fechamento do dia (sem fechamento, nada a dizer)."""
    found: list[tuple[K, Issue]] = []
    for key, trade in trades:
        close = closes.get(trade.ticker, {}).get(trade.trade_date)
        if close is None or close <= 0 or trade.unit_price.amount <= 0:
            continue
        ratio = trade.unit_price.amount / close - 1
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
                    close=close.quantize(_CENT, ROUND_HALF_EVEN),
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


def is_round_trip(sale: Trade, purchase: Trade) -> bool:
    """A compra devolve a venda: mesmo ativo, quantidade e preço, no mesmo dia ou em até um
    ano depois."""
    return (
        sale.side is TradeSide.SELL
        and purchase.side is TradeSide.BUY
        and sale.ticker == purchase.ticker
        and sale.quantity == purchase.quantity
        and sale.unit_price == purchase.unit_price
        and timedelta(0) <= purchase.trade_date - sale.trade_date <= ROUND_TRIP_WINDOW
    )


def round_trips[K](trades: Sequence[tuple[K, Trade]]) -> list[tuple[K, K, Issue]]:
    """(venda, compra, aviso) de cada saída com a primeira volta livre depois dela."""
    purchases: dict[tuple[str, Decimal, Money], list[tuple[K, Trade]]] = {}
    ordered = sorted(trades, key=lambda pair: pair[1].trade_date)
    for key, trade in ordered:
        if trade.side is TradeSide.BUY:
            same = (trade.ticker, trade.quantity, trade.unit_price)
            purchases.setdefault(same, []).append((key, trade))
    found: list[tuple[K, K, Issue]] = []
    for key, sale in ordered:
        queue = purchases.get((sale.ticker, sale.quantity, sale.unit_price), [])
        if sale.side is not TradeSide.SELL:
            continue
        # Vendas em ordem de data: a compra anterior a esta não serve a nenhuma seguinte.
        while queue and queue[0][1].trade_date < sale.trade_date:
            queue.pop(0)
        if not queue or not is_round_trip(sale, queue[0][1]):
            continue
        back, purchase = queue.pop(0)
        issue = Issue(
            IssueKind.ROUND_TRIP,
            sale.ticker,
            trade_date=sale.trade_date,
            price=sale.unit_price,
            quantity=sale.quantity,
            back_on=purchase.trade_date,
        )
        found.append((key, back, issue))
    return found


@dataclass(frozen=True, slots=True)
class LoanExit:
    """Ações que saíram da custódia sem preço no extrato (empréstimo), sem a volta no mesmo
    arquivo. Não mexe na posição: elas continuam da pessoa."""

    day: date
    ticker: str
    quantity: Decimal


def is_loan_return(out: LoanExit, purchase: Trade) -> bool:
    """A compra pode ser a volta: mesmo ativo e quantidade, em até um ano da saída."""
    return (
        purchase.side is TradeSide.BUY
        and out.ticker == purchase.ticker
        and out.quantity == purchase.quantity
        and timedelta(0) <= purchase.trade_date - out.day <= ROUND_TRIP_WINDOW
    )


def loan_returns[K](
    exits: Sequence[LoanExit], trades: Sequence[tuple[K, Trade]]
) -> list[tuple[K, Issue]]:
    """(compra, aviso) da primeira compra livre depois de cada saída."""
    purchases: dict[tuple[str, Decimal], list[tuple[K, Trade]]] = {}
    for key, trade in sorted(trades, key=lambda pair: pair[1].trade_date):
        if trade.side is TradeSide.BUY:
            purchases.setdefault((trade.ticker, trade.quantity), []).append((key, trade))
    found: list[tuple[K, Issue]] = []
    for out in sorted(exits, key=lambda item: item.day):
        queue = purchases.get((out.ticker, out.quantity), [])
        while queue and queue[0][1].trade_date < out.day:
            queue.pop(0)
        if not queue or not is_loan_return(out, queue[0][1]):
            continue
        key, purchase = queue.pop(0)
        issue = Issue(
            IssueKind.LOAN_RETURN,
            purchase.ticker,
            trade_date=purchase.trade_date,
            price=purchase.unit_price,
            quantity=purchase.quantity,
            out_on=out.day,
        )
        found.append((key, issue))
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


@dataclass(frozen=True, slots=True)
class RightsBook:
    """Direitos e recibos de subscrição (fora do ledger, ADR 0030) e as conversões."""

    moves: Sequence[RightsMove] = ()
    conversions: Sequence[Conversion] = ()


def income_issues(
    entries: Iterable[LedgerEntry],
    rows: Sequence[IncomeCheck],
    rights: RightsBook = RightsBook(),
) -> list[tuple[uuid.UUID, Issue]]:
    """Proventos por cota sem cotas na data com e do extrato com quantidade que não bate.

    Sem a data com (o extrato da B3 não traz), vale qualquer quantidade que a carteira teve
    na janela: no começo dela, depois de cada lançamento do ativo dentro dela e no
    pagamento. Uma compra entre a data com e o pagamento não vira aviso.

    Rendimento de um recibo ou direito (HGLG13: o pro rata até a conversão) é conferido com
    os recibos que a pessoa tinha (`rights`), não com o ledger."""
    ledger = list(entries)
    days_of = _entry_days(ledger)
    rights_days: dict[str, set[date]] = {}
    for move in rights.moves:
        rights_days.setdefault(move.ticker, set()).add(move.day)
    for conversion in rights.conversions:
        root = code_parts(conversion.ticker)
        for code, days in rights_days.items():
            parts = code_parts(code)
            if root is not None and parts is not None and parts[0] == root[0]:
                days.add(conversion.day)
    wanted = [
        (row, compared) for row in rows if (compared := _compared_days(row, days_of, rights_days))
    ]
    if not wanted:
        return []
    pairs = {(row.ticker, day) for row, row_days in wanted for day in row_days}
    quantities = quantities_at(ledger, {p for p in pairs if p[0] not in rights_days})
    quantities.update(
        rights_held_at(rights.moves, rights.conversions, [p for p in pairs if p[0] in rights_days])
    )

    def held(ticker: str, day: date) -> Decimal:
        return quantities.get((ticker, day), Decimal(0))

    found: list[tuple[uuid.UUID, Issue]] = []
    for row, row_days in wanted:
        first = held(row.ticker, row_days[0])
        if row.per_share:
            if first <= 0:
                kind = IssueKind.INCOME_WITHOUT_POSITION
                found.append((row.id, _income_issue(kind, row, first)))
        elif not any(_same_shares(row, held(row.ticker, day)) for day in row_days):
            kind = IssueKind.INCOME_QUANTITY_MISMATCH
            found.append((row.id, _income_issue(kind, row, first)))
    return found


def _same_shares(row: IncomeCheck, held: Decimal) -> bool:
    """A quantidade paga é a da carteira. Num papel da B3, a fração que sobrou de um evento
    (até o leilão) pode ficar fora de um dos lados: 52 e 52,1 são a mesma posição."""
    paid = row.quantity
    if paid is None or paid == held:
        return paid == held
    whole = int(held)
    return (
        code_parts(row.ticker) is not None
        and whole > 0
        and int(paid) == whole
        and whole in {paid, held}
    )


def _entry_days(ledger: Sequence[LedgerEntry]) -> dict[str, list[date]]:
    """Os dias com lançamento de cada ativo, em ordem."""
    days: dict[str, set[date]] = {}
    for entry in ledger:
        days.setdefault(entry.ticker, set()).add(_day(entry))
    return {ticker: sorted(found) for ticker, found in days.items()}


def _compared_days(
    row: IncomeCheck,
    days_of: Mapping[str, Sequence[date]],
    rights_days: Mapping[str, Collection[date]],
) -> list[date]:
    """Os dias em que a quantidade paga é comparada com a da carteira; vazio = não confere."""
    if row.per_share and row.ex_date is not None:
        return [row.ex_date]
    if not row.imported or row.quantity is None:
        return []
    known = rights_days.get(row.ticker)
    if known is None and row.ticker not in days_of and is_rights_code(row.ticker):
        return []  # nenhum movimento do recibo guardado: nada com que comparar
    entry_days = sorted(known) if known is not None else days_of.get(row.ticker, [])
    return _check_days(row, entry_days)


def _check_days(row: IncomeCheck, entry_days: Sequence[date]) -> list[date]:
    """Os dias em que a quantidade do extrato pode ter valido; o primeiro é o mostrado."""
    if row.ex_date is not None:
        return [row.ex_date]
    start = row.pay_date - _EX_DATE_WINDOW
    low = bisect_right(entry_days, start)
    high = bisect_right(entry_days, row.pay_date)
    return [row.pay_date, start, *entry_days[low:high]]


def _income_issue(kind: IssueKind, row: IncomeCheck, held: Decimal) -> Issue:
    return Issue(
        kind,
        row.ticker,
        pay_date=row.pay_date,
        ex_date=row.ex_date,
        quantity=row.quantity,
        held=held,
    )


def _plain(value: Decimal | None) -> str:
    return "" if value is None else format(value.normalize(), "f")


def fingerprint(issue: Issue) -> str:
    """A impressão do aviso confirmado: tipo, ativo, datas, valor e quantidades. Editar o
    lançamento (ou a carteira mudar na data comparada) muda a impressão e o aviso volta.
    O fechamento e o desvio ficam de fora: dependem do cache de cotações, não do lançamento."""
    parts = [
        issue.kind.value,
        issue.ticker,
        "" if issue.trade_date is None else issue.trade_date.isoformat(),
        "" if issue.price is None else _plain(issue.price.amount),
        "" if issue.pay_date is None else issue.pay_date.isoformat(),
        "" if issue.ex_date is None else issue.ex_date.isoformat(),
        _plain(issue.quantity),
        _plain(issue.held),
    ]
    # Só neste tipo: um campo a mais nos outros faria voltar o que a pessoa já confirmou.
    if issue.back_on is not None:
        parts.append(issue.back_on.isoformat())
    if issue.out_on is not None:
        parts.append(issue.out_on.isoformat())
    return "|".join(parts)
