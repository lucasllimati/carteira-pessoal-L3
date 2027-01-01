"""Conferência dos proventos lançados com o histórico do provedor (Yahoo, com opt-in).

Lê o ledger e os proventos da pessoa, pede ao provedor os proventos por ação dos
ativos dela (só os tickers saem da máquina) e devolve as diferenças para revisar
(`domain/income_check.py`). Nada é gravado aqui: quem grava, a pedido da pessoa, é
`income_estimates.py`, com as mesmas `fetch` e `compare`.

O que já tem um estimado (da B3 ou do Yahoo) não conta como faltando.

Os lançamentos reais sem data com (o extrato da B3 não a traz) ganham uma **proposta**:
`IncomeCheck.dates` (ver `propose_dates`). Nada muda sem a pessoa escolher.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from carteira.adapters.persistence.repositories import IncomeRepository, LedgerRepository
from carteira.application.income import IncomeView, list_income
from carteira.domain.calendar import YearMonth
from carteira.domain.income import IncomeEvent
from carteira.domain.income_check import (
    MAX_PAY_GAP_DAYS,
    CheckItem,
    CheckStatus,
    DateProposal,
    ProviderDividend,
    check_ticker,
    propose_dates,
)
from carteira.domain.income_estimates import com_date, same_event
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.market import DividendHistoryProvider, PaymentDateProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.position import quantities_at

MAX_MONTHS = 240
MAX_TICKERS = 100  # o mesmo teto de ativos por pedido do provedor

# O período que o plano gratuito da Massive cobre, igual para todos.
PAYMENT_DATES_DAYS = 730

type Dividends = Mapping[str, Sequence[tuple[date, Decimal]] | None]
type PaymentDates = Mapping[str, Mapping[date, date]]  # ativo -> data-ex -> pagamento


@dataclass(frozen=True, slots=True)
class DateChange:
    """A data com proposta para os lançamentos reais de um pagamento (`ids`)."""

    ids: tuple[uuid.UUID, ...]
    proposal: DateProposal

    @property
    def com_date(self) -> date:
        return com_date(self.proposal.ex_date)


@dataclass(frozen=True, slots=True)
class IncomeCheck:
    start: date
    items: list[CheckItem]
    dates: list[DateChange]  # data com que falta nos lançamentos reais (a pessoa escolhe)
    checked: list[str]  # ativos que o provedor respondeu
    failed: list[str]  # ativos sem resposta agora (rede, prazo): tentar de novo
    skipped: list[str]  # além do teto de ativos por conferência


@dataclass(frozen=True, slots=True)
class Period:
    """Os últimos `months` meses (o atual conta) ou, com `start`, as datas escolhidas."""

    months: int
    start: date | None = None
    end: date | None = None


@dataclass(frozen=True, slots=True)
class CheckInput:
    """O que a conferência lê do banco, numa transação curta (antes de chamar o Yahoo)."""

    start: date
    end: date | None  # só com as datas escolhidas
    lookback: date
    entries: list[LedgerEntry]
    recorded: list[IncomeEvent]
    ids: dict[int, uuid.UUID]  # id() do evento em `recorded` -> id da linha
    fixed: set[int]  # id() dos lançados à mão só com o total
    b3: list[IncomeView]  # estimados dos anúncios da B3 (ADR 0011)
    yahoo: list[IncomeView]  # estimados do Yahoo (ADR 0025)
    currencies: dict[str, Currency]


def load_check_input(
    ledger: LedgerRepository,
    income_repo: IncomeRepository,
    user_id: uuid.UUID,
    *,
    today: date,
    period: Period,
) -> CheckInput:
    months = max(1, min(period.months, MAX_MONTHS))
    start = period.start or YearMonth.from_date(today).shift(1 - months).first_day()
    entries = ledger.list_ledger(user_id)
    views = list_income(income_repo, ledger, user_id)
    lookback = start - timedelta(days=MAX_PAY_GAP_DAYS)
    # Antes de `lookback` um pagamento não tem par possível: nem entra na conta.
    real = [
        view for view in views if view.origin != "auto" and lookback <= view.event.pay_date <= today
    ]
    recorded = [view.event for view in real]
    estimated = [view for view in views if view.origin == "auto"]
    currencies: dict[str, Currency] = {}
    for entry in entries:
        if isinstance(entry, Trade):
            currencies.setdefault(entry.ticker, entry.unit_price.currency)
        elif isinstance(entry, CorporateEvent):
            currencies.setdefault(entry.ticker, entry.currency)
    for event in (view.event for view in views if view.origin != "auto"):
        currencies.setdefault(event.ticker, event.amount.currency)
    return CheckInput(
        start=start,
        end=period.end,
        lookback=lookback,
        entries=entries,
        recorded=recorded,
        ids={id(view.event): view.id for view in real},
        fixed={
            id(view.event)
            for view in real
            if view.origin == "manual" and view.event.per_share is None
        },
        b3=[view for view in estimated if view.event.per_share is None],
        yahoo=[view for view in estimated if view.event.per_share is not None],
        currencies=currencies,
    )


def fetch(data: CheckInput, provider: DividendHistoryProvider, *, today: date) -> Dividends:
    """O histórico dos ativos, sem conexão do banco aberta. `None` ou ausente: sem resposta."""
    wanted = sorted(data.currencies)[:MAX_TICKERS]
    requests = {t: (data.currencies[t], data.lookback, today) for t in wanted}
    return provider.dividends(requests) if requests else {}


def fetch_payment_dates(
    data: CheckInput, dividends: Dividends, provider: PaymentDateProvider | None, *, today: date
) -> PaymentDates:
    """O dia do pagamento dos proventos em dólar, também sem conexão aberta. Só pergunta dos
    ativos em que o histórico achou provento recente (cripto e quem não paga não saem)."""
    since = today - timedelta(days=PAYMENT_DATES_DAYS)
    wanted = [
        ticker
        for ticker, series in dividends.items()
        if data.currencies.get(ticker) is Currency.USD
        and any(ex >= since for ex, _ in series or ())
    ]
    return provider.payment_dates(wanted, since) if provider and wanted else {}


def compare(
    data: CheckInput, found: Dividends, *, with_yahoo: bool = True, with_dates: bool = True
) -> IncomeCheck:
    """As diferenças. Um ativo cuja conta não fecha (resposta absurda) entra em `failed`
    sem derrubar os outros. `with_yahoo=False` ignora os estimados que vieram do Yahoo;
    `with_dates=False` pula as propostas de data com (a gravação só as calcula se pedidas)."""
    tickers = sorted(data.currencies)
    wanted, skipped = tickers[:MAX_TICKERS], tickers[MAX_TICKERS:]
    answered = {t: series for t in wanted if (series := found.get(t)) is not None}
    held = quantities_at(
        data.entries, {(t, com_date(ex)) for t, series in answered.items() for ex, _ in series}
    )
    estimated: dict[str, list[date]] = {}
    for view in [*data.b3, *(data.yahoo if with_yahoo else [])]:
        if view.event.ex_date is not None:
            estimated.setdefault(view.event.ticker, []).append(view.event.ex_date)
    recorded: dict[str, list[IncomeEvent]] = {}
    for event in data.recorded:
        recorded.setdefault(event.ticker, []).append(event)
    items: list[CheckItem] = []
    dates: list[DateChange] = []
    failed = [t for t in wanted if t not in answered]
    checked: list[str] = []
    for ticker, series in answered.items():
        quantity_before = {
            ex: quantity
            for ex, _ in series
            if (quantity := held.get((ticker, com_date(ex)))) is not None
        }
        provider = [ProviderDividend(ex, amount) for ex, amount in series]
        try:
            found_items = check_ticker(
                ticker,
                data.currencies[ticker],
                provider,
                quantity_before,
                recorded.get(ticker, []),
                start=data.start,
            )
            proposals = (
                propose_dates(
                    ticker,
                    data.currencies[ticker],
                    provider,
                    quantity_before,
                    recorded.get(ticker, []),
                )
                if with_dates
                else []
            )
        except ArithmeticError:
            failed.append(ticker)
            continue
        days = estimated.get(ticker, [])
        items += [
            replace(item, fix_id=_fix_id(item, data))
            for item in found_items
            if not (item.status is CheckStatus.MISSING and _has_estimate(item, days))
        ]
        dates += [
            DateChange(tuple(data.ids[id(event)] for event in proposal.events), proposal)
            for proposal in proposals
        ]
        checked.append(ticker)
    items.sort(key=lambda i: (i.ex_date or i.pay_date or data.start, i.ticker, i.status.value))
    dates.sort(key=lambda d: (d.proposal.pay_date, d.proposal.ticker))
    return IncomeCheck(
        start=data.start,
        items=items,
        dates=dates,
        checked=sorted(checked),
        failed=sorted(failed),
        skipped=skipped,
    )


def _has_estimate(item: CheckItem, days: Sequence[date]) -> bool:
    if item.ex_date is None:
        return False
    com = com_date(item.ex_date)
    return any(same_event(com, day) for day in days)


def _fix_id(item: CheckItem, data: CheckInput) -> uuid.UUID | None:
    """O lançamento que pode virar por cota: valor diferente, par certo, à mão e fixo."""
    if item.status is not CheckStatus.DIFFERENT or not item.sure:
        return None
    key = id(item.events[0])
    return data.ids[key] if key in data.fixed else None


def check_income(
    data: CheckInput, provider: DividendHistoryProvider, *, today: date
) -> IncomeCheck:
    """Pede ao provedor e compara: a conferência inteira, só leitura."""
    found = compare(data, fetch(data, provider, today=today))
    if data.end is None:
        return found
    # Datas escolhidas: o pagamento manda; sem ele (o que falta), a data-ex.
    return replace(
        found,
        items=[i for i in found.items if _inside(data, i.pay_date or i.ex_date)],
        dates=[d for d in found.dates if _inside(data, d.proposal.pay_date)],
    )


def _inside(data: CheckInput, day: date | None) -> bool:
    return day is not None and data.start <= day and (data.end is None or day <= data.end)
