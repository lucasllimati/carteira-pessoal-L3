"""Visão consolidada da família (ADR 0021): o patrimônio da pessoa somado às carteiras
que outras pessoas compartilharam com ela (ADR 0018).

- Só leitura. Entram só as carteiras com acesso vigente; cada uma é **registrada na
  auditoria do dono antes** de ser lida (`open_for_family`), com os mesmos tetos diários
  da visão de uma carteira (contados junto com ela). A que bateu o teto fica fora da
  soma, e a tela avisa. Cada pessoa soma até `MAX_FAMILY_SUMS_PER_DAY` vezes por dia,
  para não gastar sozinha o teto diário dos donos.
- Na hora de ler (`build_overview`), cada acesso é conferido de novo: se o dono tirou o
  acesso entre o registro e a leitura, a carteira sai da soma.
- Da carteira alheia saem só somas por classe e moeda: nada de ativos, quantidades,
  preço médio, vendas, instituição ou metas. Cotações só se o dono permitiu (e a pessoa
  pediu); sem elas, a posição vale o custo.
- Da pessoa entram todas as carteiras dela. Investimentos por valor entram todos com
  valor, inclusive a reserva: é patrimônio. Finanças (contas e cartões) ficam fora dos
  dois lados, como na ADR 0018.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    HoldingRepository,
    LedgerRepository,
)
from carteira.adapters.persistence.shares import ShareEntry
from carteira.application import imports
from carteira.application import shares as share_cases
from carteira.application.allocation import resolve_classes
from carteira.application.holdings import list_holdings
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.family import (
    MAX_FAMILY_SHARES,
    MAX_FAMILY_SUMS_PER_DAY,
    ClassAmount,
    sum_by_class,
)
from carteira.domain.market import Quote, QuoteProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.position import Position
from carteira.domain.portfolio.valuation import value_positions

SUMMED = "family.summed"
_BAD = "Não deu para somar esta carteira agora."
_DAY = timedelta(days=1)


class TooManySharesError(share_cases.InvalidShareError):
    """Pediu mais carteiras do que cabem numa soma."""


class TooManySumsError(share_cases.TooManyViewsError):
    """Teto diário de somas da pessoa atingido."""


@dataclass(frozen=True, slots=True)
class Skipped:
    """Compartilhada com a pessoa, mas fora da soma (teto diário ou carteiras demais)."""

    share_id: uuid.UUID
    portfolio_name: str
    owner_email: str
    reason: str


@dataclass(frozen=True, slots=True)
class Opened:
    share_ids: tuple[uuid.UUID, ...]
    skipped: tuple[Skipped, ...]


@dataclass(frozen=True, slots=True)
class PortfolioPart:
    name: str
    share_id: uuid.UUID | None  # None nas carteiras da própria pessoa
    quotes_used: bool


@dataclass(slots=True)
class Person:
    is_self: bool
    email: str | None  # de quem compartilhou; None para a própria pessoa
    portfolios: list[PortfolioPart] = field(default_factory=list)
    classes: list[ClassAmount] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class Overview:
    quotes_requested: bool
    people: tuple[Person, ...]
    skipped: tuple[Skipped, ...]


def _skip(entry: ShareEntry, reason: str) -> Skipped:
    return Skipped(entry.row.id, entry.portfolio_name, entry.email, reason)


def open_for_family(
    repos: share_cases.Repositories,
    viewer_id: uuid.UUID,
    wanted: Sequence[uuid.UUID] | None,
    now: datetime,
) -> Opened:
    """Registra, na auditoria de cada dono, a leitura das carteiras que vão para a soma.

    `wanted` escolhe quais compartilhadas somar (None = todas). Um id que não é um acesso
    recebido por esta pessoa (alheio, revogado ou inventado) recusa o pedido inteiro.
    """
    received = repos.shares.received(viewer_id)
    if received or wanted:
        # Só conta (e grava) quando há algo alheio: somar só o que é seu não gasta nada.
        repos.portfolios.lock_user(viewer_id)  # o teto não passa por corrida
        if repos.audit.count_since(viewer_id, SUMMED, now - _DAY) >= MAX_FAMILY_SUMS_PER_DAY:
            raise TooManySumsError("Muitas somas hoje. Tente de novo amanhã.")
    if wanted is not None:
        if len(wanted) > MAX_FAMILY_SHARES:
            raise TooManySharesError(f"Escolha até {MAX_FAMILY_SHARES} carteiras.")
        mine = {entry.row.id for entry in received}
        if any(share_id not in mine for share_id in wanted):
            raise share_cases.ShareNotFoundError("Acesso não encontrado.")
        chosen = set(wanted)
        received = [entry for entry in received if entry.row.id in chosen]
    opened: list[uuid.UUID] = []
    skipped = [_skip(e, "Carteiras demais para somar.") for e in received[MAX_FAMILY_SHARES:]]
    for entry in received[:MAX_FAMILY_SHARES]:
        try:
            share_cases.open_shared(repos, viewer_id, entry.row.id, now, family_view=True)
        except share_cases.TooManyViewsError:
            skipped.append(_skip(entry, "Muitas aberturas hoje."))
        else:
            opened.append(entry.row.id)
    if opened:
        repos.audit.record(
            viewer_id, SUMMED, f"Soma da família com {plural.count(len(opened), 'carteira')}"
        )
    return Opened(tuple(opened), tuple(skipped))


@dataclass(frozen=True, slots=True)
class _Source:
    owner_id: uuid.UUID
    portfolio_id: uuid.UUID
    part: PortfolioPart
    positions: tuple[Position, ...]


def build_overview(
    db: Session,
    repos: share_cases.Repositories,
    viewer_id: uuid.UUID,
    opened: Opened,
    *,
    provider: QuoteProvider,
    quotes: bool,
) -> Overview:
    """Monta a soma; cada acesso é conferido de novo (pode ter saído depois do registro)."""
    me = Person(is_self=True, email=None)
    skipped: list[Skipped] = []
    people: dict[uuid.UUID, Person] = {viewer_id: me}
    sources: list[_Source] = []
    for row in PortfolioRepository(db).list_rows(viewer_id):
        part = PortfolioPart(row.name, None, quotes_used=quotes)
        sources.append(_Source(viewer_id, row.id, part, _positions(db, viewer_id, row.id)))
    for share_id in opened.share_ids:
        try:
            access = share_cases.check_access(repos, viewer_id, share_id)
        except share_cases.ShareNotFoundError:
            continue  # o dono tirou o acesso agora há pouco: sai da soma
        people.setdefault(access.owner_id, Person(is_self=False, email=access.owner_email))
        part = PortfolioPart(access.portfolio_name, share_id, quotes and access.allow_quotes)
        try:
            positions = _positions(db, access.owner_id, access.portfolio_id)
        except (ArithmeticError, DomainError):
            skipped.append(Skipped(share_id, access.portfolio_name, access.owner_email, _BAD))
            continue
        sources.append(_Source(access.owner_id, access.portfolio_id, part, positions))
    market = _quotes(sources, provider) if quotes else {}
    amounts: dict[uuid.UUID, list[ClassAmount]] = {owner: [] for owner in people}
    overrides = {owner: AssetRepository(db).classes(owner) for owner in people}
    for source in sources:
        prices = market if source.part.quotes_used else {}
        try:
            found = _amounts(db, source, prices, overrides[source.owner_id])
        except (ArithmeticError, DomainError):
            if source.part.share_id is None:
                raise  # a carteira da própria pessoa: o erro aparece como nas outras telas
            email = people[source.owner_id].email or ""
            skipped.append(Skipped(source.part.share_id, source.part.name, email, _BAD))
            continue
        people[source.owner_id].portfolios.append(source.part)
        amounts[source.owner_id].extend(found)
    for owner, person in people.items():
        person.classes = sum_by_class(amounts[owner])
    shown = [p for p in people.values() if p.is_self or p.portfolios]
    return Overview(quotes, tuple(shown), (*opened.skipped, *skipped))


def _positions(db: Session, owner: uuid.UUID, portfolio_id: uuid.UUID) -> tuple[Position, ...]:
    state = imports.load_portfolio(LedgerRepository(db, portfolio_id), owner).state
    return tuple(sorted(state.positions.values(), key=lambda p: p.ticker))


def _quotes(sources: Sequence[_Source], provider: QuoteProvider) -> dict[str, Quote]:
    """Um pedido só, e só com os códigos das carteiras em que a cotação é permitida."""
    wanted: dict[str, Currency] = {
        p.ticker: p.total_cost.currency
        for source in sources
        if source.part.quotes_used
        for p in source.positions
    }
    return dict(provider.get_quotes(wanted)) if wanted else {}


def _amounts(
    db: Session, source: _Source, prices: dict[str, Quote], overrides: dict[str, str]
) -> list[ClassAmount]:
    owner = source.owner_id
    classes = resolve_classes(
        ((p.ticker, p.total_cost.currency) for p in source.positions), overrides
    )
    items = [
        ClassAmount(classes[item.position.ticker], item.current_value)
        for item in value_positions(source.positions, prices)
    ]
    holdings = list_holdings(HoldingRepository(db, source.portfolio_id), owner)
    items.extend(
        ClassAmount(view.asset_class, view.summary.current_value)
        for view in holdings
        if view.summary.current_value.amount > 0
    )
    return items
