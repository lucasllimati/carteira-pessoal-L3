"""Conta e sessão: cadastro (fechado por padrão), login, logout e quem está logado."""

from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import SessionRepository, UserRepository
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    app_settings,
    client_ip,
    require_web_client,
    sessions,
    users,
)
from carteira.api.throttle import MAX_FAILURES, MAX_FAILURES_PER_IP, LoginThrottle
from carteira.application import auth
from carteira.core.config import Settings
from carteira.core.security import HashingBusyError, WeakPasswordError

router = APIRouter(prefix="/auth", tags=["auth"])

Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
AppSettings = Annotated[Settings, Depends(app_settings)]
ClientIp = Annotated[str, Depends(client_ip)]

_TOO_MANY = "Muitas tentativas. Aguarde alguns minutos e tente de novo."
_BUSY = "Serviço ocupado. Tente de novo em instantes."


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class AccountOut(BaseModel):
    email: str


def _throttle(request: Request) -> LoginThrottle:
    throttle: LoginThrottle = request.app.state.login_throttle
    return throttle


def _set_session_cookie(
    request: Request, response: Response, token: str, settings: Settings
) -> None:
    # Local roda em http; atrás de proxy https (Cloudflare) ou fora do local, só https.
    behind_https = request.headers.get("x-forwarded-proto", "").lower() == "https"
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth.SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.is_protected_env or behind_https,
        path="/",
    )


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_web_client)],
)
def register(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: Credentials,
    request: Request,
    response: Response,
    settings: AppSettings,
    user_repo: Users,
    session_repo: Sessions,
    ip: ClientIp,
) -> AccountOut:
    if settings.is_protected_env:
        # Fora do local nunca (contas da família virão por convite).
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cadastro fechado.")
    try:
        # Entrada inválida é recusada antes de qualquer acesso ao banco.
        auth.check_registration(body.email, body.password)
    except (auth.InvalidEmailError, WeakPasswordError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    # No local, só a primeira conta, ou todas com ALLOW_REGISTRATION=true.
    if not (settings.allow_registration or user_repo.count() == 0):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cadastro fechado.")
    if not _throttle(request).attempt([f"ip:{ip}"], MAX_FAILURES_PER_IP):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        email, token = auth.register(user_repo, session_repo, body.email, body.password)
    except (auth.InvalidEmailError, WeakPasswordError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except auth.EmailInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    _set_session_cookie(request, response, token, settings)
    return AccountOut(email=email)


@router.post("/login", dependencies=[Depends(require_web_client)])
def login(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: Credentials,
    request: Request,
    response: Response,
    settings: AppSettings,
    user_repo: Users,
    session_repo: Sessions,
    ip: ClientIp,
) -> AccountOut:
    throttle = _throttle(request)
    pair_key = f"login:{body.email.strip().lower()[:254]}|{ip}"
    if not (
        throttle.attempt([pair_key], MAX_FAILURES)
        and throttle.attempt([f"ip:{ip}"], MAX_FAILURES_PER_IP)
    ):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        email, token = auth.login(user_repo, session_repo, body.email, body.password)
    except auth.InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    throttle.reset(pair_key)
    _set_session_cookie(request, response, token, settings)
    return AccountOut(email=email)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def logout(
    response: Response,
    session_repo: Sessions,
    carteira_session: Annotated[str | None, Cookie()] = None,
) -> None:
    if carteira_session:
        auth.logout(session_repo, carteira_session)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user_id: CurrentUserId, user_repo: Users) -> AccountOut:
    user = user_repo.get(user_id)
    if user is None:  # pragma: no cover - sessão aponta para usuário apagado (cascade evita)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    return AccountOut(email=user.email)
