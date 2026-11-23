"""Conta e sessão: cadastro (fechado por padrão), login, logout e quem está logado.

Com a verificação em duas etapas ligada, `POST /auth/login` com a senha certa não abre
sessão: devolve `two_factor_required` e um cookie HttpOnly com o desafio (5 min);
`POST /auth/login/2fa` troca o desafio e o código por uma sessão.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    app_settings,
    audit,
    client_ip,
    password_resets,
    require_web_client,
    sessions,
    two_factor,
    users,
)
from carteira.api.throttle import MAX_FAILURES, MAX_FAILURES_PER_IP, LoginThrottle
from carteira.application import auth, passwords
from carteira.application import two_factor as second_step
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError
from carteira.core.security import HashingBusyError, WeakPasswordError

router = APIRouter(prefix="/auth", tags=["auth"])

Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
Audit = Annotated[AuditRepository, Depends(audit)]
AppSettings = Annotated[Settings, Depends(app_settings)]
ClientIp = Annotated[str, Depends(client_ip)]
Resets = Annotated[PasswordResetRepository, Depends(password_resets)]

_TOO_MANY = "Muitas tentativas. Aguarde alguns minutos e tente de novo."
_BUSY = "Serviço ocupado. Tente de novo em instantes."
CHALLENGE_COOKIE = "carteira_2fa"


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class AccountOut(BaseModel):
    email: str


class LoginOut(BaseModel):
    email: str | None
    two_factor_required: bool = False


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=32)


def _pair_key(email: str, ip: str) -> str:
    return f"login:{email.strip().lower()[:254]}|{ip}"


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


def set_session_cookie(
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
    if not _throttle(request).attempt({f"ip:{ip}": MAX_FAILURES_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        email, token = auth.register(user_repo, session_repo, body.email, body.password)
    except (auth.InvalidEmailError, WeakPasswordError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except auth.EmailInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    set_session_cookie(request, response, token, settings)
    return AccountOut(email=email)


def _set_challenge_cookie(
    request: Request, response: Response, token: str, settings: Settings
) -> None:
    behind_https = request.headers.get("x-forwarded-proto", "").lower() == "https"
    response.set_cookie(
        CHALLENGE_COOKIE,
        token,
        max_age=int(second_step.CHALLENGE_TTL.total_seconds()),
        httponly=True,
        samesite="strict",
        secure=settings.is_protected_env or behind_https,
        path="/",
    )


@router.post("/login", dependencies=[Depends(require_web_client)])
def login(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: Credentials,
    request: Request,
    response: Response,
    settings: AppSettings,
    user_repo: Users,
    session_repo: Sessions,
    second_repo: TwoFactor,
    ip: ClientIp,
) -> LoginOut:
    throttle = _throttle(request)
    pair_key = _pair_key(body.email, ip)
    if not throttle.attempt({pair_key: MAX_FAILURES, f"ip:{ip}": MAX_FAILURES_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        email, user_id = auth.authenticate(user_repo, body.email, body.password)
    except auth.InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    if second_step.is_enabled(second_repo, user_id):
        # O par e-mail+IP só zera quando a segunda etapa der certo: com a senha vazada,
        # cada login novo continua contando ali.
        challenge = second_step.start_challenge(second_repo, user_id, datetime.now(UTC))
        _set_challenge_cookie(request, response, challenge, settings)
        return LoginOut(email=None, two_factor_required=True)
    throttle.reset(pair_key)
    set_session_cookie(request, response, auth.start_session(session_repo, user_id), settings)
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
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        user_id, token, used = second_step.finish_challenge(
            user_repo,
            second_repo,
            session_repo,
            audit_repo,
            token=challenge,
            code=body.code,
            master_key=settings.app_master_key.get_secret_value(),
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
    set_session_cookie(request, response, token, settings)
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
def me(user_id: CurrentUserId, user_repo: Users) -> AccountOut:
    user = user_repo.get(user_id)
    if user is None:  # pragma: no cover - sessão aponta para usuário apagado (cascade evita)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    return AccountOut(email=user.email)


class ResetIn(BaseModel):
    token: str = Field(min_length=1, max_length=128)
    new_password: str = Field(max_length=256)


@router.post(
    "/password/reset",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def reset_password(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ResetIn,
    request: Request,
    user_repo: Users,
    session_repo: Sessions,
    reset_repo: Resets,
    audit_repo: Audit,
    ip: ClientIp,
) -> None:
    """Senha nova com o link de uso único gerado pelo administrador (ADR 0010).

    Encerra todas as sessões e não abre outra: a pessoa entra com a senha nova (e o
    código do 2FA, que continua ligado). Link inválido, usado ou vencido: mensagem única.
    """
    if not _throttle(request).attempt({f"reset-ip:{ip}": MAX_FAILURES_PER_IP}):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _TOO_MANY)
    try:
        user_id = passwords.reset_password(
            user_repo,
            reset_repo,
            session_repo,
            token=body.token,
            new_password=body.new_password,
            now=datetime.now(UTC),
        )
    except WeakPasswordError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except passwords.InvalidResetLinkError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY) from None
    audit_repo.record(user_id, "password.reset", "Senha redefinida pelo link do administrador")
