"""Dependências compartilhadas: banco, configurações, usuário atual e anti-CSRF."""

import uuid
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import (
    database_url,
    make_engine,
    make_session_factory,
    transaction,
)
from carteira.adapters.persistence.repositories import (
    LedgerRepository,
    SessionRepository,
    UserRepository,
)
from carteira.application.auth import user_for_token
from carteira.core.config import Settings, get_settings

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


def users(db: DbSession) -> UserRepository:
    return UserRepository(db)


def sessions(db: DbSession) -> SessionRepository:
    return SessionRepository(db)


def ledger(db: DbSession) -> LedgerRepository:
    return LedgerRepository(db)
