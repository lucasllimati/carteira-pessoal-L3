"""Central de inconsistências da carteira em uso (`domain/portfolio/issues.py`).

Custo a informar, custo zero, troca de código, venda maior que a posição (lançada assim
mesmo, para corrigir depois) e ação que saiu e voltou (empréstimo?) saem só do ledger.
Os avisos de provento (por cota sem cotas na data com, extrato que não bate; ADR 0023)
cruzam o ledger com os proventos da mesma carteira; o rendimento dos recibos de subscrição
(HGLG13), com os recibos que a pessoa tinha (ADR 0030), não com o ledger. O preço fora da curva
precisa dos fechamentos públicos: só com o opt-in de cotações (`history` não nulo),
pelo mesmo cache da série de valor (ADR 0006: vai só o código do ativo, a série inteira).
Nos últimos 5 anos a comparação é com o fechamento do próprio dia; antes disso, com o último
fechamento até `OLD_CLOSE_DAYS` dias antes, com folga maior. O valor
fora do padrão compara as negociações entre si e vale sem cotação.
"""

import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.price_history import HISTORY_START, PriceStore, closes_for
from carteira.application.trades import TradeView, list_trades
from carteira.application.value_history import MAX_SERIES_TICKERS
from carteira.domain.asset_group import is_rights_code
from carteira.domain.errors import DomainError
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry, Trade
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.issues import (
    CONFIRMABLE,
    OLD_TOLERANCE,
    IncomeCheck,
    Issue,
    IssueKind,
    RightsBook,
    fingerprint,
    income_issues,
    loan_returns,
    position_issues,
    price_outliers,
    round_trips,
    sale_shortfalls,
    value_outliers,
)
from carteira.domain.portfolio.rights import Conversion
from carteira.domain.portfolio.value_history import daily_start

OLD_CLOSE_DAYS = 10


class IssuePrices(PriceStore, Protocol):
    """O cache de preços com a leitura que só a central usa."""

    def last_close_before(
        self, asked: Iterable[tuple[str, Currency, date]], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]: ...


def _rights_book(
    ledger: LedgerRepository, user_id: uuid.UUID, entries: Sequence[LedgerEntry]
) -> RightsBook:
    """Recibos e direitos da carteira (ADR 0030) e as conversões (subscrições do código
    principal): o rendimento pro rata dos recibos é conferido com eles."""
    return RightsBook(
        moves=ledger.list_rights_for_tax(user_id),
        conversions=[
            Conversion(entry.event_date, entry.ticker, entry.quantity)
            for entry in entries
            if isinstance(entry, CorporateEvent) and entry.kind is CorporateEventKind.SUBSCRIPTION
        ],
    )


@dataclass(frozen=True, slots=True)
class IssueView:
    issue: Issue
    # Preço ou valor fora da curva e venda maior que a posição: a negociação a corrigir.
    trade_id: uuid.UUID | None = None
    other_id: uuid.UUID | None = None  # saiu e voltou: a compra que devolve a venda
    income_id: uuid.UUID | None = None  # aviso de provento: o provento a conferir


@dataclass(frozen=True, slots=True)
class IssuesReport:
    items: list[IssueView]
    prices_checked: bool  # os preços foram comparados com os fechamentos
    confirmed: int = 0  # avisos escondidos porque a pessoa os confirmou


class IssueRefNotFoundError(DomainError):
    """A negociação ou o provento do aviso não existe nesta carteira da pessoa."""


MAX_FINGERPRINT = 200


def load_issues(
    ledger: LedgerRepository,
    prices: IssuePrices,
    history: PriceHistoryProvider | None,
    user_id: uuid.UUID,
    *,
    today: date,
) -> IssuesReport:
    """Os avisos da carteira, sem os que a pessoa confirmou e não mudaram desde então."""
    report = _collect(ledger, prices, history, user_id, today=today)
    confirmed = ledger.confirmations(user_id)
    if not confirmed:
        return report
    kept: list[IssueView] = []
    for view in report.items:
        if _is_confirmed(view, confirmed):
            continue
        kept.append(view)
    return IssuesReport(kept, report.prices_checked, len(report.items) - len(kept))


def ref_of(view: IssueView) -> uuid.UUID | None:
    """A negociação ou o provento que o aviso aponta (o que se confirma)."""
    return view.income_id if view.income_id is not None else view.trade_id


def _is_confirmed(view: IssueView, confirmed: Mapping[tuple[str, uuid.UUID], str]) -> bool:
    ref = ref_of(view)
    if view.issue.kind not in CONFIRMABLE or ref is None:
        return False
    return confirmed.get((view.issue.kind.value, ref)) == fingerprint(view.issue)


def confirm_issue(
    ledger: LedgerRepository, user_id: uuid.UUID, kind: str, ref_id: uuid.UUID, print_: str
) -> None:
    """Guarda a confirmação ("está certo assim") de um aviso desta carteira. A impressão
    vem do próprio aviso (`fingerprint`); se não for dele, só deixa de esconder."""
    try:
        issue_kind = IssueKind(kind)
    except ValueError:
        raise IssueRefNotFoundError("Este aviso não pode ser confirmado.") from None
    if issue_kind not in CONFIRMABLE:
        raise IssueRefNotFoundError("Este aviso não pode ser confirmado.")
    if len(print_) > MAX_FINGERPRINT or not print_.startswith(f"{issue_kind.value}|"):
        raise IssueRefNotFoundError("Aviso não encontrado.")
    income = issue_kind in {IssueKind.INCOME_WITHOUT_POSITION, IssueKind.INCOME_QUANTITY_MISMATCH}
    if not ledger.owns_issue_ref(user_id, income=income, ref_id=ref_id):
        raise IssueRefNotFoundError("Aviso não encontrado.")
    ledger.confirm_issue(user_id, issue_kind.value, ref_id, print_)


def _collect(
    ledger: LedgerRepository,
    prices: IssuePrices,
    history: PriceHistoryProvider | None,
    user_id: uuid.UUID,
    *,
    today: date,
) -> IssuesReport:
    entries = ledger.list_ledger(user_id)
    items = [IssueView(issue) for issue in position_issues(entries)]
    rows = ledger.income().check_rows(user_id)
    # Parte alugada: a empresa paga só as ações que ficaram e o tomador reembolsa o resto. A
    # quantidade de cada linha não é a da posição, e não há o que conferir.
    split = {(row.ticker, row.pay_date) for row in rows if row.reimbursement}
    checks = [
        IncomeCheck(
            id=row.id,
            ticker=row.ticker,
            pay_date=row.pay_date,
            ex_date=row.ex_date,
            quantity=None if (row.ticker, row.pay_date) in split else row.quantity,
            per_share=row.per_share is not None,
            imported=row.import_id is not None,
        )
        for row in rows
    ]
    items += [
        IssueView(issue, income_id=row_id)
        for row_id, issue in income_issues(
            entries,
            checks,
            # Só lê os recibos quando há provento num código de direito ou recibo.
            _rights_book(ledger, user_id, entries)
            if any(is_rights_code(check.ticker) for check in checks)
            else RightsBook(),
        )
    ]
    every = list_trades(ledger, user_id)
    in_order = sorted(every, key=lambda v: (v.trade.trade_date, v.created_at, v.id))
    events = [entry for entry in entries if not isinstance(entry, Trade)]
    items += [
        IssueView(issue, row_id) for row_id, issue in sale_shortfalls(_pairs(in_order), events)
    ]
    # Só linhas de arquivo: o que a pessoa digitou ela sabe o que é.
    from_file = [view for view in in_order if view.import_id is not None]
    trips = round_trips(_pairs(from_file))
    items += [IssueView(issue, out, back) for out, back, issue in trips]
    paired = {back for _, back, _ in trips}
    alone = _pairs(view for view in from_file if view.id not in paired)
    items += [
        IssueView(issue, trade_id)
        for trade_id, issue in loan_returns(ledger.list_loan_exits(user_id), alone)
    ]
    sizes = [IssueView(issue, row_id) for row_id, issue in value_outliers(_pairs(every))]
    if history is None:
        return IssuesReport(items + sizes, prices_checked=False)
    first_daily = daily_start(today)
    views = [view for view in every if HISTORY_START <= view.trade.trade_date < today]
    wanted: dict[str, tuple[Currency, date | None]] = {}
    for view in views:
        currency, last = wanted.get(view.trade.ticker, (view.trade.unit_price.currency, None))
        day = view.trade.trade_date
        wanted[view.trade.ticker] = (currency, day if last is None else max(last, day))
    if len(wanted) > MAX_SERIES_TICKERS:
        return IssuesReport(items + sizes, prices_checked=False)
    recent = [view for view in views if view.trade.trade_date >= first_daily]
    old = [view for view in views if view.trade.trade_date < first_daily]
    closes = closes_for(
        prices, history, wanted, sorted({v.trade.trade_date for v in recent}), today
    )
    # Só o que o cache cobre de fato. A cobertura é da instalação, não deste pedido: com o
    # provedor fora do ar, o residual é o aceito no threat model (o código já foi consultado).
    covered = prices.coverages((ticker, currency) for ticker, (currency, _) in wanted.items())
    trusted: dict[str, dict[date, Decimal]] = {}
    for ticker, series in closes.items():
        span = covered.get((ticker, wanted[ticker][0])) if ticker in wanted else None
        if span is not None:
            trusted[ticker] = {
                day: close for day, close in series.items() if span[0] <= day <= span[1]
            }
    outliers = price_outliers(_pairs(recent), trusted)
    outliers += price_outliers(
        _pairs(old),
        _old_closes(prices, old, covered),
        tolerance=OLD_TOLERANCE,
    )
    # O preço errado já explica o valor alto: um aviso por negociação.
    priced = {trade_id for trade_id, _ in outliers}
    items += [IssueView(issue, trade_id) for trade_id, issue in outliers]
    items += [view for view in sizes if view.trade_id not in priced]
    return IssuesReport(items, prices_checked=True)


def _pairs(views: Iterable[TradeView]) -> list[tuple[uuid.UUID, Trade]]:
    return [(view.id, view.trade) for view in views]


def _old_closes(
    prices: IssuePrices,
    views: Sequence[TradeView],
    covered: Mapping[tuple[str, Currency], tuple[date, date]],
) -> dict[str, dict[date, Decimal]]:
    """O último fechamento antes de cada negociação antiga: uma linha por (ativo, dia), nunca
    o histórico inteiro (o cache é diário desde 2000)."""
    asked: set[tuple[str, Currency, date]] = set()
    for view in views:
        key = (view.trade.ticker, view.trade.unit_price.currency)
        day = view.trade.trade_date
        span = covered.get(key)
        if span is not None and span[0] <= day <= span[1]:
            asked.add((*key, day))
    return prices.last_close_before(asked, OLD_CLOSE_DAYS)
