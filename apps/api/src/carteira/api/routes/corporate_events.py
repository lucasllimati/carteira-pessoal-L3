"""Eventos da B3: desdobro, grupamento, bonificação, subscrição e amortização.

Sempre do usuário da sessão. Evento de outra pessoa (ou id inválido) = 404. Excluir um
evento importado deixa a chave lembrada (importar de novo não o traz); editar e informar o
custo por ação valem também para os importados. `GET /corporate-events/search` procura em
fonte pública os que faltam (ADR 0031) e os preços oficiais (ADR 0048), sem gravar.
"""

import threading
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.cvm_bonuses import CvmBonusProvider
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    CorporateEventRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    PortfolioHeader,
    Today,
    audit,
    events,
    get_session_factory,
    ledger,
    logged_in_user_id,
    require_web_client,
    resolve_portfolio,
)
from carteira.api.formatting import plain
from carteira.api.report_gate import (
    ReportBusyError,
    ReportGate,
    get_income_check_gate,
    get_income_sync_gate,
)
from carteira.api.routes.income import get_income_provider
from carteira.api.routes.portfolio import yahoo_provider
from carteira.application import corporate_events as cases
from carteira.application import event_search as search_cases
from carteira.domain.errors import DomainError
from carteira.domain.income_auto import AnnouncementProvider
from carteira.domain.ledger import CorporateEvent, CorporateEventKind
from carteira.domain.market import SplitHistoryProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.event_prices import BonusProvider, PriceHint

router = APIRouter(prefix="/corporate-events", tags=["eventos"])
Events = Annotated[CorporateEventRepository, Depends(events)]
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
_NOT_FOUND = "Evento não encontrado."


class EventIn(BaseModel):
    event_date: date
    ticker: str = Field(min_length=1, max_length=12)
    kind: Literal["split", "reverse_split", "bonus", "subscription", "amortization"]
    quantity: Decimal = Field(gt=0, max_digits=28, decimal_places=10)
    currency: Literal["BRL", "USD"] = "BRL"
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=8)

    def to_event(self) -> CorporateEvent:
        currency = Currency(self.currency)
        return CorporateEvent(
            event_date=self.event_date,
            ticker=self.ticker,
            kind=CorporateEventKind(self.kind),
            quantity=self.quantity,
            currency=currency,
            unit_cost=None if self.unit_cost is None else Money(self.unit_cost, currency),
        )


class CostIn(BaseModel):
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=20, decimal_places=8)


class EventOut(BaseModel):
    id: uuid.UUID
    event_date: date
    ticker: str
    kind: str
    quantity: str
    currency: str
    unit_cost: str | None
    cost_pending: bool
    manual: bool
    import_file_name: str | None
    created_at: datetime


class CreatedOut(BaseModel):
    id: uuid.UUID


class MissingEventOut(BaseModel):
    """Um evento que falta. Nada foi gravado: a pessoa confere e lança."""

    ticker: str
    ex_date: date
    kind: Literal["split", "reverse_split", "bonus"]
    sure: bool  # o tipo veio da B3; senão é um palpite pelo fator
    currency: str
    held: str  # posição antes do evento
    quantity: str  # o que lançar (em reais, ações inteiras; no grupamento, a nova quantidade)
    exact: str  # a conta com a fração, que a B3 leiloa
    unit_cost: str | None  # valor por ação da bonificação no formulário da CVM
    notice_url: str | None  # o comunicado da empresa na CVM, quando o valor só está no texto


class PendingCostOut(BaseModel):
    """Evento já lançado, sem custo, com o que as fontes oficiais dizem dele."""

    event_id: uuid.UUID
    event_date: date
    ticker: str
    kind: Literal["bonus", "subscription"]
    quantity: str
    unit_cost: str | None
    notice_url: str | None


class OpenOfferOut(BaseModel):
    """Subscrição com prazo aberto de um ativo da carteira."""

    ticker: str
    com_date: date
    last_day: date
    price: str
    percentage: str
    held: str
    rights: str
    total: str  # para exercer tudo


class EventSearchOut(BaseModel):
    items: list[MissingEventOut]
    failed: list[str]  # ativos sem o histórico agora, ou cujos lançamentos não fecham
    skipped: list[str]  # além do teto de ativos por busca
    official: bool  # a B3 respondeu tudo
    costs: list[PendingCostOut]
    offers: list[OpenOfferOut]


def get_split_provider() -> SplitHistoryProvider:
    """O mesmo provedor das cotações (substituível nos testes)."""
    return yahoo_provider()


_BONUSES: CvmBonusProvider | None = None
_BONUSES_LOCK = threading.Lock()


def get_bonus_provider() -> BonusProvider:
    """Um por processo: o índice da CVM vale por um dia."""
    global _BONUSES  # noqa: PLW0603 - índice baixado reaproveitado
    with _BONUSES_LOCK:
        if _BONUSES is None:
            _BONUSES = CvmBonusProvider()
        return _BONUSES


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None


def _hint(hint: PriceHint | None) -> dict[str, str | None]:
    price = None if hint is None or hint.price is None else plain(hint.price)
    return {"unit_cost": price, "notice_url": None if hint is None else hint.url}


@router.get("")
def list_events(user_id: CurrentUserId, repo: Events, ledger_repo: Ledger) -> list[EventOut]:
    return [
        EventOut(
            id=view.id,
            event_date=view.event.event_date,
            ticker=view.event.ticker,
            kind=view.event.kind.value,
            quantity=plain(view.event.quantity),
            currency=view.event.currency.value,
            unit_cost=None if view.event.unit_cost is None else plain(view.event.unit_cost.amount),
            cost_pending=view.event.cost_pending,
            manual=view.import_id is None,
            import_file_name=view.import_file_name,
            created_at=view.created_at,
        )
        for view in cases.list_events(ledger_repo, repo, user_id)
    ]


@router.get("/search", dependencies=[Depends(require_web_client)])
def search_events(  # noqa: PLR0917 - sessão, provedores, travas e data injetados
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    announced: Annotated[AnnouncementProvider, Depends(get_income_provider)],
    history: Annotated[SplitHistoryProvider, Depends(get_split_provider)],
    bonuses: Annotated[BonusProvider, Depends(get_bonus_provider)],
    yahoo_gate: Annotated[ReportGate, Depends(get_income_check_gate)],
    b3_gate: Annotated[ReportGate, Depends(get_income_sync_gate)],
    today: Today,
    x_carteira_portfolio: PortfolioHeader = None,
) -> EventSearchOut:
    """Desdobros, grupamentos e bonificações públicos que faltam na carteira em uso (ADR
    0031), com os preços oficiais e as subscrições abertas (ADR 0048). Só leitura; o banco não
    fica preso durante as consultas. Divide as travas da busca de proventos: uma por pessoa em
    cada fonte, qualquer que seja a rota."""
    try:
        with yahoo_gate.slot(user_id), b3_gate.slot(user_id):
            with transaction(factory) as session:
                portfolio_id = resolve_portfolio(
                    PortfolioRepository(session), user_id, x_carteira_portfolio
                )
                data = search_cases.load_portfolio(session, user_id, portfolio_id)
            result = search_cases.search(data, announced, history, bonuses, today=today)
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Já há uma busca rodando. Espere ela terminar."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível conferir os eventos com os dados salvos.",
        ) from None
    return EventSearchOut(
        items=[
            MissingEventOut(
                ticker=item.event.ticker,
                ex_date=item.event.ex_date,
                kind=item.event.kind.value,
                sure=item.event.sure,
                currency=item.currency.value,
                held=plain(item.held),
                quantity=plain(item.quantity),
                exact=plain(item.exact),
                **_hint(result.hints.get(item.event)),
            )
            for item in result.items
        ],
        costs=[
            PendingCostOut(
                event_id=item.id,
                event_date=item.event.event_date,
                ticker=item.event.ticker,
                kind=item.event.kind.value,
                quantity=plain(item.event.quantity),
                **_hint(hint),
            )
            for item, hint in result.costs
        ],
        offers=[
            OpenOfferOut(
                ticker=item.offer.ticker,
                com_date=item.offer.com_date,
                last_day=item.offer.last_day,
                price=plain(item.offer.price),
                percentage=plain(item.offer.percentage),
                held=plain(item.held),
                rights=plain(item.rights),
                total=plain(item.total),
            )
            for item in result.offers
        ],
        failed=result.failed,
        skipped=result.skipped,
        official=result.official,
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_event(
    body: EventIn, user_id: CurrentUserId, repo: Events, ledger_repo: Ledger, audit_repo: Audit
) -> CreatedOut:
    try:
        event_id = cases.create_event(ledger_repo, repo, audit_repo, user_id, body.to_event())
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return CreatedOut(id=event_id)


@router.put("/{event_id}", dependencies=[Depends(require_web_client)])
def update_event(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    event_id: str,
    body: EventIn,
    user_id: CurrentUserId,
    repo: Events,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> CreatedOut:
    """Corrige um evento (manual ou do extrato); o id não muda."""
    parsed = _parse_id(event_id)
    try:
        cases.update_event(ledger_repo, repo, audit_repo, user_id, parsed, body.to_event())
    except cases.EventNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return CreatedOut(id=parsed)


@router.put(
    "/{event_id}/cost",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def set_cost(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    event_id: str,
    body: CostIn,
    user_id: CurrentUserId,
    repo: Events,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> Response:
    parsed = _parse_id(event_id)
    row = repo.get(user_id, parsed)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    cost = None if body.unit_cost is None else Money(body.unit_cost, Currency(row.currency))
    try:
        cases.set_unit_cost(ledger_repo, repo, audit_repo, user_id, parsed, cost)
    except cases.EventNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_event(
    event_id: str, user_id: CurrentUserId, repo: Events, ledger_repo: Ledger, audit_repo: Audit
) -> Response:
    try:
        cases.delete_event(ledger_repo, repo, audit_repo, user_id, _parse_id(event_id))
    except cases.EventNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except cases.EventInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except DomainError as exc:  # teto de exclusões lembradas por pessoa
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
