"""Buscar eventos que faltam (ADR 0031): desdobro, grupamento e bonificação em fonte pública.

Só leitura: devolve o que falta e a quantidade a lançar (`domain/portfolio/event_search.py`);
a pessoa confere, informa o custo da bonificação e grava pelo mesmo caminho do evento à mão
(`corporate_events.create_event`). Como na busca de proventos, lê numa transação curta e
pergunta sem conexão do banco aberta. Só os códigos saem: 4 letras para a B3 e o ticker
para o Yahoo. Uma fonte que falha não derruba a outra, e um ativo cujos lançamentos não
fecham sai como não conferido, sem derrubar os demais.

A mesma busca traz os preços oficiais (ADR 0048): o da subscrição (B3), o da bonificação ou o
comunicado dela (CVM, arquivos inteiros e só quando falta algum valor) e as subscrições com
prazo aberto. São sugestões: quem grava é a pessoa.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    CorporateEventRepository,
    IncomeRepository,
    LedgerRepository,
    to_corporate_event,
)
from carteira.application.income_auto import Sources, Wanted, wanted_codes
from carteira.application.income_check import MAX_TICKERS
from carteira.domain.errors import DomainError
from carteira.domain.income_auto import AnnouncementProvider
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry
from carteira.domain.market import SplitHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import crypto_base
from carteira.domain.portfolio.event_prices import (
    BonusProvider,
    CompanyBonuses,
    OpenOffer,
    PriceHint,
    SubscriptionOffer,
    bonus_hint,
    needs_price,
    open_offers,
    percentage_of,
    subscription_hint,
)
from carteira.domain.portfolio.event_search import (
    MissingEvent,
    PublicEvent,
    from_ratio,
    ledger_currencies,
    merge,
    missing_events,
)

_CODE_LENGTH = 4


@dataclass(frozen=True, slots=True)
class PendingCost:
    """Bonificação ou subscrição que já está na carteira, sem o custo por ação."""

    id: uuid.UUID
    event: CorporateEvent


@dataclass(frozen=True, slots=True)
class Feeds:
    announced: AnnouncementProvider
    history: SplitHistoryProvider
    bonuses: BonusProvider | None = None


@dataclass(frozen=True, slots=True)
class SearchInput:
    entries: Mapping[str, Sequence[LedgerEntry]]  # por ativo
    currencies: dict[str, Currency]
    wanted: Wanted
    pending: Sequence[PendingCost] = ()  # os lançados sem o custo por ação


@dataclass(frozen=True, slots=True)
class EventSearch:
    items: list[MissingEvent]
    # Sem o histórico (Yahoo), ou com lançamentos que não fecham: ficam sem conferir agora.
    failed: list[str]
    skipped: list[str]  # além do teto de ativos por busca
    official: bool  # a B3 respondeu tudo o que foi perguntado
    hints: Mapping[PublicEvent, PriceHint] = field(default_factory=dict)  # dos que faltam
    costs: Sequence[tuple[PendingCost, PriceHint]] = ()  # só os que têm sugestão
    offers: Sequence[OpenOffer] = ()


def load(sources: Sources, events: CorporateEventRepository, user_id: uuid.UUID) -> SearchInput:
    entries = sources.ledger.list_ledger(user_id)
    currencies = {
        ticker: currency
        for ticker, currency in ledger_currencies(entries).items()
        if crypto_base(ticker) is None
    }
    mine: defaultdict[str, list[LedgerEntry]] = defaultdict(list)
    for entry in entries:
        if entry.ticker in currencies:
            mine[entry.ticker].append(entry)
    recorded = [PendingCost(row.id, to_corporate_event(row)) for row in events.list_rows(user_id)]
    return SearchInput(
        mine,
        currencies,
        wanted_codes(sources, user_id),
        [item for item in recorded if needs_price(item.event)],
    )


def load_portfolio(session: Session, user_id: uuid.UUID, portfolio_id: uuid.UUID) -> SearchInput:
    return load(
        Sources(
            LedgerRepository(session, portfolio_id),
            IncomeRepository(session, portfolio_id),
            AssetRepository(session),
        ),
        CorporateEventRepository(session, portfolio_id),
        user_id,
    )


def waiting(
    factory: sessionmaker[Session],
    user_id: uuid.UUID,
    portfolios: Iterable[uuid.UUID],
    feeds: Feeds,
    *,
    today: date,
) -> tuple[int, list[OpenOffer]]:
    """Para o aviso do dia: quantos eventos esperam a confirmação da pessoa e as subscrições
    abertas, em todas as carteiras. Custo sem preço oficial não conta: não há o que confirmar."""
    pending = 0
    offers: list[OpenOffer] = []
    for portfolio_id in portfolios:
        with transaction(factory) as session:
            data = load_portfolio(session, user_id, portfolio_id)
        found = search(data, feeds.announced, feeds.history, feeds.bonuses, today=today)
        pending += len(found.items) + sum(hint.price is not None for _, hint in found.costs)
        offers += found.offers
    return pending, offers


def _by_ticker(events: Iterable[PublicEvent]) -> dict[str, list[PublicEvent]]:
    found: defaultdict[str, list[PublicEvent]] = defaultdict(list)
    for event in events:
        found[event.ticker].append(event)
    return found


def search(
    data: SearchInput,
    announced: AnnouncementProvider,
    history: SplitHistoryProvider,
    bonuses: BonusProvider | None = None,
    *,
    today: date,
) -> EventSearch:
    tickers = sorted(data.currencies)
    chosen, skipped = tickers[:MAX_TICKERS], tickers[MAX_TICKERS:]
    if not chosen:
        return EventSearch([], [], [], official=True)
    answers = history.splits({ticker: data.currencies[ticker] for ticker in chosen})
    past: list[PublicEvent] = []
    failed: set[str] = set()
    for ticker in chosen:
        found = answers.get(ticker)
        if found is None:
            failed.add(ticker)
            continue
        built = [from_ratio(ticker, day, ratio, data.currencies[ticker]) for day, ratio in found]
        past += [event for event in built if event is not None]
    codes = {ticker[:_CODE_LENGTH] for ticker in chosen}
    companies, funds = data.wanted.companies & codes, data.wanted.funds & codes
    fetched = announced.announcements(companies=companies, funds=funds)
    official, older = _by_ticker(fetched.events), _by_ticker(past)
    items: list[MissingEvent] = []
    for ticker in chosen:
        events = merge(official.get(ticker, []), older.get(ticker, []))
        currency = {ticker: data.currencies[ticker]}
        try:
            items += missing_events(data.entries[ticker], events, currency, today=today)
        except (DomainError, ArithmeticError):
            failed.add(ticker)
    hints, costs = _prices(items, data.pending, set(chosen), fetched.offers, bonuses)
    offers: list[OpenOffer] = []
    for ticker in chosen:
        mine = [offer for offer in fetched.offers if offer.ticker == ticker]
        try:
            offers += open_offers(mine, data.entries, today=today)
        except (DomainError, ArithmeticError):
            failed.add(ticker)
    return EventSearch(
        items,
        sorted(failed),
        skipped,
        official=not (fetched.failed or fetched.events_failed),
        hints=hints,
        costs=costs,
        offers=sorted(offers, key=lambda item: (item.offer.last_day, item.offer.ticker)),
    )


def _prices(
    items: Sequence[MissingEvent],
    pending: Sequence[PendingCost],
    chosen: set[str],
    offers: Sequence[SubscriptionOffer],
    bonuses: BonusProvider | None,
) -> tuple[dict[PublicEvent, PriceHint], list[tuple[PendingCost, PriceHint]]]:
    """Os preços oficiais do que falta lançar e do que já entrou sem custo. A CVM só é lida
    quando há bonificação em reais sem o valor: são dezenas de megabytes."""
    missing = [
        item.event
        for item in items
        if item.event.kind is CorporateEventKind.BONUS and item.currency is Currency.BRL
    ]
    waiting_cost = [
        item
        for item in pending
        if item.event.ticker in chosen and item.event.currency is Currency.BRL
    ]
    asks_cvm = missing or any(i.event.kind is CorporateEventKind.BONUS for i in waiting_cost)
    published: Mapping[str, CompanyBonuses] = bonuses.bonuses() if bonuses and asks_cvm else {}
    hints: dict[PublicEvent, PriceHint] = {}
    for event in missing:
        company = published.get(event.ticker[:_CODE_LENGTH])
        if hint := bonus_hint(event.ex_date, company, percentage_of(event.ratio)):
            hints[event] = hint
    costs: list[tuple[PendingCost, PriceHint]] = []
    for item in waiting_cost:
        recorded = item.event
        found = (
            subscription_hint(recorded.ticker, recorded.event_date, offers)
            if recorded.kind is CorporateEventKind.SUBSCRIPTION
            else bonus_hint(recorded.event_date, published.get(recorded.ticker[:_CODE_LENGTH]))
        )
        if found is not None:
            costs.append((item, found))
    return hints, costs
