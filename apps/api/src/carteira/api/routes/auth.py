"""Conta e sessão: cadastro (só local), login, logout e quem está logado."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import SessionRepository, UserRepository
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    app_settings,
    require_web_client,
    sessions,
    users,
)
from carteira.api.throttle import LoginThrottle
from carteira.application import auth
from carteira.core.config import Settings
from carteira.core.security import WeakPasswordError

router = APIRouter(prefix="/auth", tags=["auth"])


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class AccountOut(BaseModel):
    email: str


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth.SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.is_protected_env,  # local roda em http; fora dele, só https
        path="/",
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_web_client)],
)
def register(
    body: Credentials,
    response: Response,
    settings: Annotated[Settings, Depends(app_settings)],
    user_repo: Annotated[UserRepository, Depends(users)],
    session_repo: Annotated[SessionRepository, Depends(sessions)],
) -> AccountOut:
    if settings.is_protected_env:
        # Fora do ambiente local, contas novas virão por convite (fase família).
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cadastro fechado.")
    try:
        email, token = auth.register(user_repo, session_repo, body.email, body.password)
    except (auth.InvalidEmailError, WeakPasswordError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except auth.EmailInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    _set_session_cookie(response, token, settings)
    return AccountOut(email=email)


@router.post("/login", dependencies=[Depends(require_web_client)])
def login(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: Credentials,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(app_settings)],
    user_repo: Annotated[UserRepository, Depends(users)],
    session_repo: Annotated[SessionRepository, Depends(sessions)],
) -> AccountOut:
    throttle: LoginThrottle = request.app.state.login_throttle
    key = body.email.strip().lower()
    if throttle.is_blocked(key):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Aguarde alguns minutos e tente de novo.",
        )
    try:
        email, token = auth.login(user_repo, session_repo, body.email, body.password)
    except auth.InvalidCredentialsError as exc:
        throttle.record_failure(key)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from None
    throttle.reset(key)
    _set_session_cookie(response, token, settings)
    return AccountOut(email=email)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def logout(
    response: Response,
    session_repo: Annotated[SessionRepository, Depends(sessions)],
    carteira_session: Annotated[str | None, Cookie()] = None,
) -> None:
    if carteira_session:
        auth.logout(session_repo, carteira_session)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user_id: CurrentUserId, user_repo: Annotated[UserRepository, Depends(users)]) -> AccountOut:
    user = user_repo.get(user_id)
    if user is None:  # pragma: no cover - sessão aponta para usuário apagado (cascade evita)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    return AccountOut(email=user.email)
