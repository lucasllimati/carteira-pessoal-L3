"""Passkeys (WebAuthn, ADR 0022): cadastro, lista, nome e remoção na conta; login sem senha.

Conta (`/account/passkeys`, sessão + header anti-CSRF; sempre as da pessoa da sessão):
- `GET ""`: lista (nome, quando, último uso; nunca a chave).
- `POST /options` (senha e, com 2FA, o código): abre o desafio de cadastro (cookie) e
  devolve o `publicKey` para `navigator.credentials.create`.
- `POST ""` (nome + resposta do aparelho): confere e grava. 201.
- `PATCH /{id}` (nome) e `POST /{id}/remove` (senha e, com 2FA, o código). Alheia: 404.

Login (`/auth/passkey`, header anti-CSRF):
- `POST /options`: desafio de login (cookie) e o `publicKey` para `navigator.credentials.get`.
- `POST ""` (resposta do aparelho): confere e abre a sessão, mesmo com o 2FA ligado.

Os erros da segunda chamada voltam como resposta (sem exceção) para a transação gravar o
desafio consumido e a auditoria: com uma exceção, o desafio voltaria a valer.
"""

import json
import uuid
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from carteira.adapters.persistence.models import PasskeyRow
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.api import cookies
from carteira.api.cookies import PASSKEY_COOKIE
from carteira.api.deps import (
    CurrentUserId,
    app_settings,
    audit,
    client_ip,
    passkeys,
    require_web_client,
    sessions,
    two_factor,
    users,
)
from carteira.api.reauth import confirm_code_if_enabled, password_check
from carteira.api.routes.phone_notices import LoginTeller
from carteira.api.throttle import MAX_FAILURES_PER_IP, LoginThrottle
from carteira.application import passkeys as cases
from carteira.application.account import verify_current_password
from carteira.core.config import Settings

account_router = APIRouter(
    prefix="/account/passkeys", tags=["account"], dependencies=[Depends(require_web_client)]
)
auth_router = APIRouter(
    prefix="/auth/passkey", tags=["auth"], dependencies=[Depends(require_web_client)]
)

Passkeys = Annotated[PasskeyRepository, Depends(passkeys)]
Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
Audit = Annotated[AuditRepository, Depends(audit)]
AppSettings = Annotated[Settings, Depends(app_settings)]
ClientIp = Annotated[str, Depends(client_ip)]
ChallengeToken = Annotated[str | None, Cookie(alias=PASSKEY_COOKIE)]

_TOO_MANY = "Muitas tentativas. Aguarde alguns minutos e tente de novo."
OPTIONS_PER_IP = 3 * MAX_FAILURES_PER_IP
# Uma resposta do aparelho tem poucos KB; o limite do corpo da API vale por cima.
Credential = Annotated[dict[str, Any], Field(max_length=16)]


class PasskeyOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    last_used_at: datetime | None
    backed_up: bool


class ReauthIn(BaseModel):
    password: str = Field(max_length=256)
    # Obrigatório só com o 2FA ligado (código do aplicativo ou de recuperação).
    code: str | None = Field(default=None, max_length=32)


class RegisterIn(BaseModel):
    name: str = Field(max_length=200)
    credential: Credential


class RenameIn(BaseModel):
    name: str = Field(max_length=200)


class LoginIn(BaseModel):
    credential: Credential


class LoginOut(BaseModel):
    email: str


def _rp(settings: Settings) -> cases.RelyingParty:
    return cases.RelyingParty(
        rp_id=settings.webauthn_rp_id.strip().lower(),
        name=settings.webauthn_rp_name,
        origins=settings.webauthn_origin_list,
    )


def _out(row: PasskeyRow) -> PasskeyOut:
    return PasskeyOut(
        id=row.id,
        name=row.name,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        backed_up=row.backed_up,
    )


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def _refusal(detail: str, code: int = status.HTTP_400_BAD_REQUEST) -> JSONResponse:
    refused = JSONResponse({"detail": detail}, status_code=code)
    refused.delete_cookie(PASSKEY_COOKIE, path="/")
    return refused


def _reauth(
    request: Request,
    user_id: uuid.UUID,
    body: ReauthIn,
    *,
    settings: Settings,
    user_repo: UserRepository,
    second_repo: TwoFactorRepository,
) -> None:
    """Senha (e o código, com o 2FA ligado), pelo limitador de reautenticação."""
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=user_repo,
            repo=second_repo,
            code=body.code,
        )
        verify_current_password(user_repo, user_id, body.password)


@account_router.get("")
def list_passkeys(user_id: CurrentUserId, repo: Passkeys) -> list[PasskeyOut]:
    return [_out(row) for row in repo.list_for(user_id)]


@account_router.post("/options")
def registration_options(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ReauthIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
    second_repo: TwoFactor,
    repo: Passkeys,
    settings: AppSettings,
) -> dict[str, Any]:
    _reauth(request, user_id, body, settings=settings, user_repo=user_repo, second_repo=second_repo)
    user = user_repo.get(user_id)
    if user is None:  # pragma: no cover - a sessão some junto com a conta
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    try:
        ceremony = cases.start_registration(
            repo, _rp(settings), user_id=user_id, email=user.email, now=datetime.now(UTC)
        )
    except cases.PasskeyLimitError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    cookies.set_passkey_cookie(request, response, ceremony.token, settings)
    _no_store(response)
    return {"publicKey": json.loads(ceremony.options_json)}


@account_router.post("", status_code=status.HTTP_201_CREATED, response_model=PasskeyOut)
def register(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: RegisterIn,
    response: Response,
    user_id: CurrentUserId,
    repo: Passkeys,
    audit_repo: Audit,
    settings: AppSettings,
    challenge: ChallengeToken = None,
) -> PasskeyOut | JSONResponse:
    try:
        name = cases.clean_name(body.name)
    except cases.InvalidPasskeyNameError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if not challenge:
        return _refusal("O tempo para cadastrar acabou. Comece de novo.")
    try:
        row = cases.finish_registration(
            repo,
            _rp(settings),
            user_id=user_id,
            token=challenge,
            credential=body.credential,
            name=name,
            now=datetime.now(UTC),
        )
    except cases.PasskeyLimitError as exc:
        return _refusal(str(exc), status.HTTP_409_CONFLICT)
    except cases.PasskeyError as exc:
        return _refusal(str(exc))
    audit_repo.record(user_id, "passkey.added", f"Passkey cadastrada: {row.name}")
    response.delete_cookie(PASSKEY_COOKIE, path="/")
    return _out(row)


@account_router.patch("/{passkey_id}", response_model=PasskeyOut)
def rename(
    passkey_id: uuid.UUID,
    body: RenameIn,
    user_id: CurrentUserId,
    repo: Passkeys,
    audit_repo: Audit,
) -> PasskeyOut:
    try:
        cases.rename(repo, user_id, passkey_id, body.name)
    except cases.InvalidPasskeyNameError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except cases.PasskeyNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    row = repo.get(user_id, passkey_id)
    if row is None:  # pragma: no cover - acabou de ser renomeada na mesma transação
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passkey não encontrada.")
    audit_repo.record(user_id, "passkey.renamed", f"Passkey renomeada: {row.name}")
    return _out(row)


@account_router.post("/{passkey_id}/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    passkey_id: uuid.UUID,
    body: ReauthIn,
    request: Request,
    user_id: CurrentUserId,
    user_repo: Users,
    second_repo: TwoFactor,
    repo: Passkeys,
    audit_repo: Audit,
    settings: AppSettings,
) -> None:
    # Alheia ou inexistente: 404 antes de pedir a senha (não gasta a cota à toa).
    if repo.get(user_id, passkey_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Passkey não encontrada.")
    _reauth(request, user_id, body, settings=settings, user_repo=user_repo, second_repo=second_repo)
    try:
        name = cases.remove(repo, user_id, passkey_id)
    except cases.PasskeyNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    audit_repo.record(user_id, "passkey.removed", f"Passkey removida: {name}")


def _throttle(request: Request) -> LoginThrottle:
    throttle: LoginThrottle = request.app.state.login_throttle
    return throttle


@auth_router.post("/options")
def login_options(
    request: Request, response: Response, repo: Passkeys, settings: AppSettings, ip: ClientIp
) -> dict[str, Any]:
    # Sem login, cada pedido grava um desafio: limite próprio por IP (o do túnel é o
    # `CF-Connecting-IP`), com folga para quem cancela no aparelho e tenta de novo.
    if not _throttle(request).attempt({f"passkey-opt:{ip}": OPTIONS_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    ceremony = cases.start_login(repo, _rp(settings), now=datetime.now(UTC))
    cookies.set_passkey_cookie(request, response, ceremony.token, settings)
    _no_store(response)
    return {"publicKey": json.loads(ceremony.options_json)}


@auth_router.post("", response_model=LoginOut)
def login(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: LoginIn,
    request: Request,
    response: Response,
    repo: Passkeys,
    user_repo: Users,
    session_repo: Sessions,
    audit_repo: Audit,
    settings: AppSettings,
    ip: ClientIp,
    tell_login: LoginTeller,
    challenge: ChallengeToken = None,
) -> LoginOut | JSONResponse:
    if not challenge:
        return _refusal("O tempo para entrar acabou. Tente de novo.")
    # Sem zerar no sucesso (como o IP no login por senha): falhas e acertos alternados não
    # apagam o freio.
    throttle = _throttle(request)
    key = f"passkey-ip:{ip}"
    if not throttle.attempt({key: MAX_FAILURES_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        found = cases.finish_login(
            repo,
            session_repo,
            audit_repo,
            _rp(settings),
            token=challenge,
            credential=body.credential,
            now=datetime.now(UTC),
        )
    except cases.PasskeyError as exc:
        return _refusal(str(exc), status.HTTP_401_UNAUTHORIZED)
    user = user_repo.get(found.user_id)
    response.delete_cookie(PASSKEY_COOKIE, path="/")
    tell_login(found.user_id)
    cookies.set_session_cookie(request, response, found.session_token, settings)
    return LoginOut(email=user.email if user else "")
