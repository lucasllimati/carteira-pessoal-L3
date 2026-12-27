"""Visão da família (ADR 0018).

- `GET /shares`: os acessos que a pessoa deu e os que recebeu.
- `POST /shares` (`{portfolio_id, email, allow_quotes, allow_finance, allow_report, password,
  code?}`): dá
  acesso de leitura a uma carteira; pede a senha (e o código, com o 2FA ligado) pelo limitador de
  reautenticação. Além dele, um limitador próprio que **não zera quando dá certo** (5
  pedidos em 15 minutos) e até 10 acessos dados por dia: a resposta "não há conta com
  esse e-mail" não vira consulta em massa. Carteira alheia = 404; e-mail sem conta = 404.
- `DELETE /shares/{id}`: o dono tira o acesso, ou quem vê sai. Estranho = 404.
- `GET /shared/{id}?quotes=`: a carteira compartilhada, só leitura. Só para quem recebeu
  o acesso (o resto = 404). A abertura é gravada na auditoria do dono **antes** de montar
  a resposta e de pedir cotações (transação própria). Uma por pessoa de cada vez (429),
  até 100 aberturas por dia por acesso e 500 por dono (429).
- `GET /shared/{id}/finance?month=AAAA-MM`: os totais do mês em Finanças do dono (ADR
  0026), só com `allow_finance` no acesso (sem ela = 404). Só somas: saldo das contas e
  dos cartões por moeda, receitas e gastos do mês e o total por categoria. Até 12 meses. Nada de
  lançamentos, descrições, nomes de contas ou bancos. Mesma auditoria, tetos e trava.

Todas pedem o header anti-CSRF e respondem `Cache-Control: no-store`. As rotas normais
não aceitam carteira de outra pessoa: a leitura compartilhada passa só por aqui, e nada
aqui escreve nos dados do dono (além do registro da abertura). Da carteira saem só os
campos declarados abaixo: nada de vendas realizadas, instituição, aportes e resgates,
preço teto, metas ou nome de arquivo importado.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.repositories import (
    AssetGroupRepository,
    AssetRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    TwoFactorRepository,
)
from carteira.adapters.persistence.shares import ShareEntry
from carteira.api.deps import (
    CurrentUserId,
    Today,
    app_settings,
    get_session_factory,
    logged_in_user_id,
    require_web_client,
    share_repositories,
    two_factor,
)
from carteira.api.reauth import confirm_code_if_enabled, password_check
from carteira.api.report_gate import ReportBusyError, ReportGate, get_shared_gate
from carteira.api.routes.finance import calendar_month
from carteira.api.routes.income import build_overview
from carteira.api.routes.portfolio import build_portfolio_response, get_quote_provider
from carteira.api.throttle import MAX_FAILURES, LoginThrottle
from carteira.application import imports
from carteira.application import shares as cases
from carteira.application.asset_groups import income_groups
from carteira.application.finance.summary import SharedMonth, shared_month
from carteira.application.holdings import list_holdings
from carteira.application.portfolios import PortfolioNotFoundError
from carteira.application.position_metrics import MetricsInput
from carteira.core.config import Settings
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.market import QuoteProvider
from carteira.domain.portfolio.custom_classes import PersonClasses
from carteira.domain.sharing import MAX_FINANCE_MONTHS


def no_store(response: Response) -> None:
    # Dados de outra pessoa: nada fica no cache do navegador depois de o acesso sair.
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    tags=["visão da família"], dependencies=[Depends(require_web_client), Depends(no_store)]
)
Shares = Annotated[cases.Repositories, Depends(share_repositories)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
AppSettings = Annotated[Settings, Depends(app_settings)]
Factory = Annotated[sessionmaker[Session], Depends(get_session_factory)]
Viewer = Annotated[uuid.UUID, Depends(logged_in_user_id)]


class ShareIn(BaseModel, extra="forbid"):
    portfolio_id: uuid.UUID
    email: str = Field(max_length=254)
    allow_quotes: bool = False
    allow_finance: bool = False
    allow_report: bool = False
    password: str = Field(max_length=256)
    code: str | None = Field(default=None, max_length=32)


class GivenOut(BaseModel):
    id: uuid.UUID
    portfolio_id: uuid.UUID
    portfolio_name: str
    email: str
    allow_quotes: bool
    allow_finance: bool
    allow_report: bool
    created_at: datetime
    last_viewed_at: datetime | None


class ReceivedOut(BaseModel):
    id: uuid.UUID
    portfolio_name: str
    owner_email: str
    allow_quotes: bool
    allow_finance: bool
    allow_report: bool
    created_at: datetime


class SharesOut(BaseModel):
    given: list[GivenOut]
    received: list[ReceivedOut]


class CreatedShareOut(BaseModel):
    id: uuid.UUID


class _Picked(BaseModel):
    """Só os campos declarados passam: campo novo na carteira não vaza sozinho."""

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class SharedSummaryOut(_Picked):
    currency: str
    total_cost: str
    market_value: str | None
    unrealized_profit: str | None
    current_value: str
    holdings_value: str
    net_worth: str
    income_received: str


class SharedPositionOut(_Picked):
    ticker: str
    name: str | None
    asset_class: str
    currency: str
    quantity: str
    average_cost: str
    total_cost: str
    market_price: str | None
    market_value: str | None
    weight_pct: str
    income_received: str
    quote_as_of: datetime | None


class SharedHoldingOut(_Picked):
    id: uuid.UUID
    name: str
    asset_class: str
    currency: str
    is_emergency_reserve: bool
    current_value: str
    as_of: date | None
    closed: bool


class SharedPortfolioOut(_Picked):
    quotes_requested: bool
    summary: list[SharedSummaryOut]
    positions: list[SharedPositionOut]
    holdings: list[SharedHoldingOut]


class SharedIncomeSummaryOut(_Picked):
    currency: str
    total: str
    last_12_months: str
    monthly_average: str
    average_months: int  # quantos meses fechados entram na média (0 a 12)
    estimated_12_months: str  # quanto dos 12 meses é estimativa do anúncio


class SharedMonthOut(_Picked):
    month: str
    currency: str
    amount: str


class SharedEventOut(_Picked):
    id: uuid.UUID
    pay_date: date
    ticker: str
    kind: str
    amount: str
    currency: str
    source: str


class SharedIncomeOut(_Picked):
    summary: list[SharedIncomeSummaryOut]
    months: list[SharedMonthOut]
    events: list[SharedEventOut]


class SharedViewOut(BaseModel):
    portfolio_name: str
    owner_email: str
    quotes_allowed: bool
    portfolio: SharedPortfolioOut
    income: SharedIncomeOut


def _given(entry: ShareEntry) -> GivenOut:
    return GivenOut(
        id=entry.row.id,
        portfolio_id=entry.row.portfolio_id,
        portfolio_name=entry.portfolio_name,
        email=entry.email,
        allow_quotes=entry.row.allow_quotes,
        allow_finance=entry.row.allow_finance,
        allow_report=entry.row.allow_report,
        created_at=entry.row.created_at,
        last_viewed_at=entry.row.last_viewed_at,
    )


def _received(entry: ShareEntry) -> ReceivedOut:
    return ReceivedOut(
        id=entry.row.id,
        portfolio_name=entry.portfolio_name,
        owner_email=entry.email,
        allow_quotes=entry.row.allow_quotes,
        allow_finance=entry.row.allow_finance,
        allow_report=entry.row.allow_report,
        created_at=entry.row.created_at,
    )


def _not_found(exc: Exception) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))


def _count_grant_attempt(request: Request, user_id: uuid.UUID) -> None:
    throttle: LoginThrottle = request.app.state.share_throttle
    if not throttle.attempt({f"share:{user_id}": MAX_FAILURES}):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitos pedidos de compartilhamento. Aguarde alguns minutos e tente de novo.",
        )


@router.get("/shares")
def list_shares(user_id: CurrentUserId, repos: Shares) -> SharesOut:
    return SharesOut(
        given=[_given(entry) for entry in repos.shares.given(user_id)],
        received=[_received(entry) for entry in repos.shares.received(user_id)],
    )


@router.post("/shares", status_code=status.HTTP_201_CREATED)
def create_share(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ShareIn,
    request: Request,
    user_id: CurrentUserId,
    repos: Shares,
    second_repo: TwoFactor,
    settings: AppSettings,
) -> CreatedShareOut:
    _count_grant_attempt(request, user_id)
    wanted = cases.Grant(
        portfolio_id=body.portfolio_id,
        email=body.email,
        allow_quotes=body.allow_quotes,
        allow_finance=body.allow_finance,
        allow_report=body.allow_report,
        password=body.password,
    )
    try:
        with password_check(request, user_id):
            confirm_code_if_enabled(
                request,
                user_id,
                settings=settings,
                users=repos.users,
                repo=second_repo,
                code=body.code,
            )
            return CreatedShareOut(id=cases.grant(repos, user_id, wanted, datetime.now(UTC)))
    except (PortfolioNotFoundError, cases.PersonNotFoundError) as exc:
        raise _not_found(exc) from None
    except cases.InvalidShareError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.delete("/shares/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_share(share_id: uuid.UUID, user_id: CurrentUserId, repos: Shares) -> None:
    try:
        cases.remove(repos, user_id, share_id)
    except cases.ShareNotFoundError as exc:
        raise _not_found(exc) from None


def shared_slot(
    user_id: Viewer, gate: Annotated[ReportGate, Depends(get_shared_gate)]
) -> Iterator[None]:
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as exc:
        if exc.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "Aguarde a carteira anterior carregar."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Serviço ocupado. Tente de novo em instantes."
        ) from None


@router.get("/shared/{share_id}", dependencies=[Depends(shared_slot)])
def shared_view(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    share_id: uuid.UUID,
    user_id: Viewer,
    factory: Factory,
    today: Today,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query()] = False,  # noqa: FBT002 - parâmetro da URL
) -> SharedViewOut:
    try:
        # Primeiro registra e grava: os códigos nunca saem sem a abertura ficar anotada, e
        # o dono não espera a cotação para tirar o acesso.
        with transaction(factory) as session:
            cases.open_shared(share_repositories(session), user_id, share_id, datetime.now(UTC))
        with transaction(factory) as session:
            access = cases.check_access(share_repositories(session), user_id, share_id)
            wants = quotes and access.allow_quotes
            return _build_view(session, access, today, provider=provider, quotes=wants)
    except cases.ShareNotFoundError as exc:
        raise _not_found(exc) from None
    except cases.TooManyViewsError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from None


def _build_view(
    db: Session, access: cases.Access, today: date, *, provider: QuoteProvider, quotes: bool
) -> SharedViewOut:
    """Repositórios do dono, presos à carteira compartilhada, e só leitura."""
    owner = access.owner_id
    ledger = LedgerRepository(db, access.portfolio_id)
    income = IncomeRepository(db, access.portfolio_id)
    try:
        state = imports.load_portfolio(ledger, owner)
    except DomainError as exc:  # pragma: no cover - o ledger é validado em cada importação
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    groups = AssetGroupRepository(db)
    overview = build_overview(ledger, income, groups, owner, today)
    events = tuple(income.list_events(owner))
    codes = {event.ticker for event in events} | set(state.state.positions)
    portfolio = build_portfolio_response(
        state,
        quotes=quotes,
        provider=provider,
        # Só a classe-base: os nomes das classes criadas pelo dono não saem daqui.
        classes=PersonClasses(overrides=AssetRepository(db).classes(owner)),
        holdings=list_holdings(HoldingRepository(db, access.portfolio_id), owner),
        metrics=MetricsInput(
            income_events=events, today=today, groups=income_groups(groups, owner, codes)
        ),
    )
    return SharedViewOut(
        portfolio_name=access.portfolio_name,
        owner_email=access.owner_email,
        quotes_allowed=access.allow_quotes,
        portfolio=SharedPortfolioOut.model_validate(portfolio),
        income=SharedIncomeOut.model_validate(overview),
    )


class SharedBalanceOut(BaseModel):
    currency: str
    cash: str
    cards: str  # negativo = a pagar


class SharedFlowOut(BaseModel):
    month: str
    currency: str
    income: str
    expense: str


class SharedCategoryOut(BaseModel):
    name: str | None  # nulo = sem categoria
    kind: str
    currency: str
    total: str


class SharedFinanceOut(BaseModel):
    month: str
    balances: list[SharedBalanceOut]
    flows: list[SharedFlowOut]
    categories: list[SharedCategoryOut]


def recent_month(month: str, today: date) -> YearMonth:
    wanted = calendar_month(month)
    current = YearMonth.from_date(today)
    if not current.shift(1 - MAX_FINANCE_MONTHS) <= wanted <= current:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Só dá para ver os últimos 12 meses."
        )
    return wanted


@router.get("/shared/{share_id}/finance", dependencies=[Depends(shared_slot)])
def shared_finance(
    share_id: uuid.UUID,
    user_id: Viewer,
    factory: Factory,
    today: Today,
    month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")],
) -> SharedFinanceOut:
    """Totais do mês em Finanças do dono, com a permissão própria do acesso (ADR 0026)."""
    wanted = recent_month(month, today)
    try:
        # Primeiro registra e grava, como em `shared_view`.
        with transaction(factory) as session:
            cases.open_shared(
                share_repositories(session), user_id, share_id, datetime.now(UTC), finance=True
            )
        with transaction(factory) as session:
            access = cases.check_access(
                share_repositories(session), user_id, share_id, finance=True
            )
            result = shared_month(FinanceRepository(session), access.owner_id, wanted)
    except cases.ShareNotFoundError as exc:
        raise _not_found(exc) from None
    except cases.TooManyViewsError as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(exc)) from None
    return finance_out(result)


def finance_out(result: SharedMonth) -> SharedFinanceOut:
    return SharedFinanceOut(
        month=str(result.month),
        balances=[
            SharedBalanceOut(
                currency=b.currency.value, cash=f"{b.cash:.2f}", cards=f"{b.cards:.2f}"
            )
            for b in result.balances
        ],
        flows=[
            SharedFlowOut(
                month=str(f.month),
                currency=f.currency.value,
                income=f"{f.income:.2f}",
                expense=f"{f.expense:.2f}",
            )
            for f in result.flows
        ],
        categories=[
            SharedCategoryOut(
                name=c.name, kind=c.kind.value, currency=c.currency.value, total=f"{c.total:.2f}"
            )
            for c in result.categories
        ],
    )
