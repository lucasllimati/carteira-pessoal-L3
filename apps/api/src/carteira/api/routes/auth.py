"""Conta e sessão: cadastro (fechado por padrão), login, logout e quem está logado.

Com a verificação em duas etapas ligada, `POST /auth/login` com a senha certa não abre
sessão: devolve `two_factor_required` e um cookie HttpOnly com o desafio (5 min);
`POST /auth/login/2fa` troca o desafio e o código por uma sessão.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker
from starlette.background import BackgroundTask

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    InviteRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.api import cookies
from carteira.api.cookies import CHALLENGE_COOKIE
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    app_settings,
    audit,
    client_ip,
    get_session_factory,
    invites,
    passkeys,
    password_resets,
    require_web_client,
    sessions,
    two_factor,
    users,
)
from carteira.api.routes.phone_notices import LoginTeller
from carteira.api.throttle import MAX_FAILURES, MAX_FAILURES_PER_IP, LoginThrottle
from carteira.application import auth, passwords
from carteira.application import invites as invite_cases
from carteira.application import two_factor as second_step
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError
from carteira.core.security import HashingBusyError, WeakPasswordError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
Audit = Annotated[AuditRepository, Depends(audit)]
AppSettings = Annotated[Settings, Depends(app_settings)]
ClientIp = Annotated[str, Depends(client_ip)]
Resets = Annotated[PasswordResetRepository, Depends(password_resets)]
Passkeys = Annotated[PasskeyRepository, Depends(passkeys)]
Invites = Annotated[InviteRepository, Depends(invites)]

_TOO_MANY = "Muitas tentativas. Aguarde alguns minutos e tente de novo."
_BUSY = "Serviço ocupado. Tente de novo em instantes."


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class RegisterIn(Credentials):
    invite: str | None = Field(default=None, max_length=200)


class AccountOut(BaseModel):
    email: str


class MeOut(AccountOut):
    """Quem está logado. `two_factor` evita que a faixa de segurança chegue depois da tela."""

    two_factor: bool
    # Falta ligar a segunda etapa, e este servidor só abre os dados com ela.
    two_factor_setup_required: bool
    # A conta abre a tela Administração (ADR 0033); sozinho não libera nada.
    admin: bool


class LoginOut(BaseModel):
    email: str | None
    two_factor_required: bool = False


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=32)


def _pair_key(email: str, ip: str) -> str:
    return f"login:{email.strip().lower()[:254]}|{ip}"


def note_blocked_login(factory: sessionmaker[Session], email: str) -> None:
    """Avisa a dona da conta, na atividade, de muitas senhas erradas seguidas (R13).

    No máximo um aviso por hora por pessoa, para quem ataca não encher a lista."""
    with transaction(factory) as session:
        user = UserRepository(session).get_by_email(email.strip().lower())
        if user is None:
            return
        events = AuditRepository(session)
        if events.count_since(user.id, "login.blocked", datetime.now(UTC) - timedelta(hours=1)):
            return
        events.record(user.id, "login.blocked", "Muitas senhas erradas seguidas no login")


def _back_to_password(detail: str) -> JSONResponse:
    """Desafio vencido ou esgotado: a tela volta para a senha (campo `code` estável)."""
    expired = JSONResponse(
        {"detail": detail, "code": "challenge_expired"},
        status_code=status.HTTP_401_UNAUTHORIZED,
    )
    expired.delete_cookie(CHALLENGE_COOKIE, path="/")
    return expired


def _throttle(request: Request) -> LoginThrottle:
    throttle: LoginThrottle = request.app.state.login_throttle
    return throttle


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_web_client)],
)
def register(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: RegisterIn,
    request: Request,
    response: Response,
    settings: AppSettings,
    user_repo: Users,
    session_repo: Sessions,
    invite_repo: Invites,
    audit_repo: Audit,
    ip: ClientIp,
) -> AccountOut:
    if settings.is_protected_env and body.invite is None:
        # Fora do local, só com convite de quem administra o servidor.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cadastro fechado.")
    try:
        # Entrada inválida é recusada antes de qualquer acesso ao banco.
        auth.check_registration(body.email, body.password)
    except (auth.InvalidEmailError, WeakPasswordError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    # No local, só a primeira conta, ou todas com ALLOW_REGISTRATION=true; com convite, sempre.
    if body.invite is None and not (settings.allow_registration or user_repo.count() == 0):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cadastro fechado.")
    # Balde próprio: chutes de convite não esgotam o limite do login.
    if not _throttle(request).attempt({f"register:{ip}": MAX_FAILURES_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    # Se o cadastro falhar adiante (e-mail em uso), a transação desfaz e o convite não some.
    if body.invite is not None and not invite_cases.spend_invite(
        invite_repo, body.invite, now=datetime.now(UTC)
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Convite inválido ou vencido.")
    try:
        email, token = auth.register(user_repo, session_repo, body.email, body.password)
    except (auth.InvalidEmailError, WeakPasswordError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except auth.EmailInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    if body.invite is not None:
        new = user_repo.get_by_email(email)
        if new is not None:
            audit_repo.record(new.id, "account.created", "Conta aberta com convite")
    cookies.set_session_cookie(request, response, token, settings)
    return AccountOut(email=email)


@router.post("/login", dependencies=[Depends(require_web_client)], response_model=LoginOut)
def login(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: Credentials,
    request: Request,
    response: Response,
    settings: AppSettings,
    user_repo: Users,
    session_repo: Sessions,
    second_repo: TwoFactor,
    ip: ClientIp,
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    tell_login: LoginTeller,
) -> LoginOut | JSONResponse:
    throttle = _throttle(request)
    pair_key = _pair_key(body.email, ip)
    if not throttle.attempt({pair_key: MAX_FAILURES, f"ip:{ip}": MAX_FAILURES_PER_IP}):
        logger.warning("login blocked by rate limit ip=%s", ip)
        # Depois da resposta: o tempo dela não conta a quem tenta se o e-mail existe.
        first = throttle.is_full(pair_key, MAX_FAILURES) and throttle.attempt(
            {f"notice:{pair_key}": 1}
        )
        return JSONResponse(
            {"detail": _TOO_MANY},
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            background=BackgroundTask(note_blocked_login, factory, body.email) if first else None,
        )
    try:
        email, user_id = auth.authenticate(user_repo, body.email, body.password)
    except auth.InvalidCredentialsError as exc:
        # Sem o e-mail: quem erra pode ter digitado a senha nesse campo.
        logger.warning("login failed ip=%s", ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    if second_step.is_enabled(second_repo, user_id):
        # O par e-mail+IP só zera quando a segunda etapa der certo: com a senha vazada,
        # cada login novo continua contando ali.
        challenge = second_step.start_challenge(second_repo, user_id, datetime.now(UTC))
        cookies.set_challenge_cookie(request, response, challenge, settings)
        return LoginOut(email=None, two_factor_required=True)
    throttle.reset(pair_key)
    tell_login(user_id)
    cookies.set_session_cookie(
        request, response, auth.start_session(session_repo, user_id), settings
    )
    return LoginOut(email=email)


@router.post("/login/2fa", dependencies=[Depends(require_web_client)], response_model=AccountOut)
def login_second_step(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: CodeIn,
    request: Request,
    response: Response,
    settings: AppSettings,
    user_repo: Users,
    session_repo: Sessions,
    second_repo: TwoFactor,
    audit_repo: Audit,
    ip: ClientIp,
    tell_login: LoginTeller,
    challenge: Annotated[str | None, Cookie(alias=CHALLENGE_COOKIE)] = None,
) -> AccountOut | JSONResponse:
    """Código do aplicativo (ou de recuperação) para o desafio aberto pelo login.

    Erro de código devolve a resposta (sem exceção) para a transação gravar a tentativa e
    a falha na auditoria: uma exceção desfaria as duas e os limites não valeriam. Quando a
    pessoa precisa voltar para a senha, a resposta leva `code: "challenge_expired"`.
    """
    # Sem cookie não há o que conferir: recusa antes de gastar a cota do IP (senão quem
    # não tem a senha trancaria a segunda etapa de todos que chegam pelo mesmo IP).
    if not challenge:
        return _back_to_password("Entre com a senha de novo.")
    if not _throttle(request).attempt({f"2fa-ip:{ip}": MAX_FAILURES_PER_IP}):
        logger.warning("second step blocked by rate limit ip=%s", ip)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        user_id, token, used = second_step.finish_challenge(
            user_repo,
            second_repo,
            session_repo,
            audit_repo,
            token=challenge,
            code=body.code,
            keys=settings.keys,
            now=datetime.now(UTC),
        )
    except second_step.ChallengeExpiredError as exc:
        return _back_to_password(str(exc))
    except second_step.TooManyFailuresError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_429_TOO_MANY_REQUESTS)
    except second_step.TwoFactorError as exc:
        return JSONResponse({"detail": str(exc)}, status_code=status.HTTP_401_UNAUTHORIZED)
    except DecryptionError:
        # Chave mestra trocada ou ausente: o segredo não abre (nunca um erro genérico).
        return JSONResponse(
            {"detail": "A chave de cifra do servidor mudou ou está ausente (APP_MASTER_KEY)."},
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if used == "recovery":
        audit_repo.record(user_id, "2fa.recovery_used", "Entrada com um código de recuperação")
    user = user_repo.get(user_id)
    if user is not None:
        _throttle(request).reset(_pair_key(user.email, ip))
    response.delete_cookie(CHALLENGE_COOKIE, path="/")
    tell_login(user_id)
    cookies.set_session_cookie(request, response, token, settings)
    return AccountOut(email=user.email if user else "")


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
def me(
    user_id: CurrentUserId, user_repo: Users, second_repo: TwoFactor, settings: AppSettings
) -> MeOut:
    user = user_repo.get(user_id)
    if user is None:  # pragma: no cover - sessão aponta para usuário apagado (cascade evita)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    enabled = second_step.is_enabled(second_repo, user_id)
    return MeOut(
        email=user.email,
        two_factor=enabled,
        two_factor_setup_required=settings.two_factor_required and not enabled,
        admin=user.is_admin,
    )


class ResetIn(BaseModel):
    # `secrets.token_urlsafe(32)`: 43 caracteres do alfabeto base64 de URL.
    token: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    new_password: str = Field(max_length=256)


@router.post(
    "/password/reset",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
    response_model=None,
)
def reset_password(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ResetIn,
    request: Request,
    user_repo: Users,
    session_repo: Sessions,
    reset_repo: Resets,
    passkey_repo: Passkeys,
    second_repo: TwoFactor,
    audit_repo: Audit,
    ip: ClientIp,
) -> JSONResponse | None:
    """Senha nova com o link de uso único gerado pelo administrador (ADR 0010).

    Encerra todas as sessões, apaga as passkeys e não abre sessão: a pessoa entra com a
    senha nova (e o código do 2FA, que continua ligado). Link inválido: mensagem única.
    """
    if not _throttle(request).attempt({f"reset-ip:{ip}": MAX_FAILURES_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        user_id = passwords.reset_password(
            passwords.Access(user_repo, session_repo, second_repo, reset_repo, passkey_repo),
            token=body.token,
            new_password=body.new_password,
            now=datetime.now(UTC),
        )
    except WeakPasswordError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except passwords.InvalidResetLinkError as exc:
        logger.warning("password reset refused: invalid link")
        return JSONResponse(
            {"detail": str(exc), "code": "reset_link_invalid"},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    logger.info("password reset user_id=%s", user_id)
    audit_repo.record(user_id, "password.reset", "Senha redefinida pelo link do administrador")
    return None
