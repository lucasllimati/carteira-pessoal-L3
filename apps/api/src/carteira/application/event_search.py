"""Buscar eventos que faltam (ADR 0031): desdobro, grupamento e bonificação em fonte pública.

Só leitura: devolve o que falta e a quantidade a lançar (`domain/portfolio/event_search.py`);
a pessoa confere, informa o custo da bonificação e grava pelo mesmo caminho do evento à mão
(`corporate_events.create_event`). Como na busca de proventos, lê numa transação curta e
pergunta sem conexão do banco aberta. Só os códigos saem: 4 letras para a B3 e o ticker
para o Yahoo. Uma fonte que falha não derruba a outra, e um ativo cujos lançamentos não
fecham sai como não conferido, sem derrubar os demais.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date

from carteira.application.income_auto import Sources, Wanted, wanted_codes
from carteira.application.income_check import MAX_TICKERS
from carteira.domain.errors import DomainError
from carteira.domain.income_auto import AnnouncementProvider
from carteira.domain.ledger import LedgerEntry
from carteira.domain.market import SplitHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import crypto_base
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
class SearchInput:
    entries: Mapping[str, Sequence[LedgerEntry]]  # por ativo
    currencies: dict[str, Currency]
    wanted: Wanted


@dataclass(frozen=True, slots=True)
class EventSearch:
    items: list[MissingEvent]
    # Sem o histórico (Yahoo), ou com lançamentos que não fecham: ficam sem conferir agora.
    failed: list[str]
    skipped: list[str]  # além do teto de ativos por busca
    official: bool  # a B3 respondeu tudo o que foi perguntado


def load(sources: Sources, user_id: uuid.UUID) -> SearchInput:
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
    return SearchInput(mine, currencies, wanted_codes(sources, user_id))


def _by_ticker(events: Iterable[PublicEvent]) -> dict[str, list[PublicEvent]]:
    found: defaultdict[str, list[PublicEvent]] = defaultdict(list)
    for event in events:
        found[event.ticker].append(event)
    return found


def search(
    data: SearchInput,
    announced: AnnouncementProvider,
    history: SplitHistoryProvider,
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
    return EventSearch(
        items, sorted(failed), skipped, official=not (fetched.failed or fetched.events_failed)
    )
