"""Dependências compartilhadas: banco, configurações, usuário atual e anti-CSRF."""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.bcb import BcbCdiProvider
from carteira.adapters.persistence.db import (
    database_url,
    make_engine,
    make_session_factory,
    transaction,
)
from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    CorporateEventRepository,
    HoldingRepository,
    IncomeRepository,
    IndexRateRepository,
    LedgerRepository,
    PriceHistoryRepository,
    ReserveRepository,
    SessionRepository,
    TaxRepository,
    TwoFactorRepository,
    UserRepository,
    WatchlistRepository,
)
from carteira.application.auth import user_for_token
from carteira.application.imports import Repositories
from carteira.core.config import Settings, get_settings
from carteira.domain.benchmark import RateProvider

SESSION_COOKIE = "carteira_session"
WEB_CLIENT_HEADER_VALUE = "web"


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Uma engine por processo, criada sob demanda (substituída nos testes)."""
    return make_session_factory(make_engine(database_url(get_settings())))


def get_db(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> Iterator[Session]:
    """Uma transação por requisição: commit no sucesso, rollback em qualquer erro."""
    with transaction(factory) as session:
        yield session


DbSession = Annotated[Session, Depends(get_db)]


def app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def client_ip(request: Request) -> str:
    """IP de quem chamou, para o limite de tentativas.

    Usa só o endereço da conexão: headers como X-Forwarded-For são forjáveis. Atrás do
    Cloudflare Tunnel, trocar por `CF-Connecting-IP` quando a origem for o túnel.
    """
    return request.client.host if request.client else "desconhecido"


def require_web_client(
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> None:
    """Anti-CSRF: header próprio (força preflight) e recusa de `Sec-Fetch-Site: cross-site`.

    Somado ao cookie SameSite=Lax, impede que outro site dispare ações em nome do usuário.
    """
    if x_carteira_client != WEB_CLIENT_HEADER_VALUE or sec_fetch_site == "cross-site":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requisição não permitida.")


def current_user_id(
    db: DbSession,
    carteira_session: Annotated[str | None, Cookie()] = None,
) -> uuid.UUID:
    """`user_id` sempre da sessão, nunca do corpo/URL (regra security.md)."""
    if carteira_session:
        user_id = user_for_token(SessionRepository(db), carteira_session)
        if user_id is not None:
            return user_id
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")


CurrentUserId = Annotated[uuid.UUID, Depends(current_user_id)]


def logged_in_user_id(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    carteira_session: Annotated[str | None, Cookie()] = None,
) -> uuid.UUID:
    """Como `current_user_id`, mas devolve a conexão antes da rota.

    Para rotas que não usam o banco e esperam um terceiro lento (indicadores do mercado):
    a conexão não fica presa durante a chamada e o pool não esgota.
    """
    if carteira_session:
        with transaction(factory) as session:
            user_id = user_for_token(SessionRepository(session), carteira_session)
        if user_id is not None:
            return user_id
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")


def users(db: DbSession) -> UserRepository:
    return UserRepository(db)


def sessions(db: DbSession) -> SessionRepository:
    return SessionRepository(db)


def two_factor(db: DbSession) -> TwoFactorRepository:
    return TwoFactorRepository(db)


def ledger(db: DbSession) -> LedgerRepository:
    return LedgerRepository(db)


def assets(db: DbSession) -> AssetRepository:
    return AssetRepository(db)


def allocation(db: DbSession) -> AllocationRepository:
    return AllocationRepository(db)


def asset_settings(db: DbSession) -> AssetSettingsRepository:
    return AssetSettingsRepository(db)


def income(db: DbSession) -> IncomeRepository:
    return IncomeRepository(db)


def audit(db: DbSession) -> AuditRepository:
    return AuditRepository(db)


def events(db: DbSession) -> CorporateEventRepository:
    return CorporateEventRepository(db)


def holdings(db: DbSession) -> HoldingRepository:
    return HoldingRepository(db)


def reserve(db: DbSession) -> ReserveRepository:
    return ReserveRepository(db)


def index_rates(db: DbSession) -> IndexRateRepository:
    return IndexRateRepository(db)


def price_history(db: DbSession) -> PriceHistoryRepository:
    return PriceHistoryRepository(db)


def watchlist(db: DbSession) -> WatchlistRepository:
    return WatchlistRepository(db)


def tax(db: DbSession) -> TaxRepository:
    return TaxRepository(db)


@lru_cache(maxsize=1)
def _bcb_cdi() -> BcbCdiProvider:
    """Um por processo, para aproveitar o intervalo entre novas buscas."""
    return BcbCdiProvider()


def get_rate_provider(request: Request) -> RateProvider | None:
    """CDI do Banco Central; `None` com BENCHMARKS_ENABLED=false (nada sai do servidor)."""
    settings: Settings = request.app.state.settings
    return _bcb_cdi() if settings.benchmarks_enabled else None


def import_repositories(db: DbSession) -> Repositories:
    """Repositórios que uma importação toca, todos na mesma sessão (transação)."""
    return Repositories(
        ledger=LedgerRepository(db),
        income=IncomeRepository(db),
        events=CorporateEventRepository(db),
        holdings=HoldingRepository(db),
        audit=AuditRepository(db),
    )


# Brasil sem horário de verão desde 2019: usado só se o sistema não tiver a base de fusos.
_BRAZIL_FALLBACK = timezone(timedelta(hours=-3))


def today(request: Request) -> date:
    """Data de hoje no fuso do app (America/Sao_Paulo por padrão); substituível nos testes."""
    settings: Settings = request.app.state.settings
    try:
        zone: ZoneInfo | timezone = ZoneInfo(settings.app_timezone)
    except ZoneInfoNotFoundError:
        zone = _BRAZIL_FALLBACK
    return datetime.now(UTC).astimezone(zone).date()


Today = Annotated[date, Depends(today)]
