"""Verificação em duas etapas da conta (TOTP).

- `GET /account/2fa`: ligada ou não e quantos códigos de recuperação sobram.
- `POST /account/2fa/setup` (senha): segredo novo, QR e o segredo para digitar.
- `POST /account/2fa/enable` (código): liga, encerra as outras sessões e devolve os
  códigos de recuperação (só desta vez).
- `POST /account/2fa/disable` e `POST /account/2fa/recovery-codes` (senha + código).

Tudo do usuário da sessão, com o header anti-CSRF. Senha e código passam pelo limitador
de reautenticação (`api/reauth.py`); cada mudança vai para a auditoria (sem códigos nem
segredo). Respostas com segredo ou códigos levam `Cache-Control: no-store`.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    app_settings,
    audit,
    require_web_client,
    sessions,
    two_factor,
    users,
)
from carteira.api.reauth import code_check, password_check
from carteira.application import two_factor as cases
from carteira.application.account import revoke_sessions_except
from carteira.core.config import Settings

router = APIRouter(
    prefix="/account/2fa", tags=["account"], dependencies=[Depends(require_web_client)]
)
Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
Audit = Annotated[AuditRepository, Depends(audit)]
AppSettings = Annotated[Settings, Depends(app_settings)]
SessionToken = Annotated[str, Cookie(alias=SESSION_COOKIE)]


class StatusOut(BaseModel):
    enabled: bool
    recovery_codes_left: int


class PasswordIn(BaseModel):
    password: str = Field(max_length=256)


class SetupOut(BaseModel):
    secret: str
    qr_data_uri: str


class CodeIn(BaseModel):
    code: str = Field(min_length=1, max_length=32)


class PasswordCodeIn(PasswordIn):
    code: str = Field(min_length=1, max_length=32)


class RecoveryCodesOut(BaseModel):
    recovery_codes: list[str]


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("")
def get_status(user_id: CurrentUserId, repo: TwoFactor) -> StatusOut:
    found = cases.status(repo, user_id)
    return StatusOut(enabled=found.enabled, recovery_codes_left=found.recovery_codes_left)


@router.post("/setup")
def setup(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: PasswordIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
    repo: TwoFactor,
    settings: AppSettings,
) -> SetupOut:
    user = user_repo.get(user_id)
    label = user.email.split("@", 1)[0] if user else "conta"
    with code_check(request, user_id, settings) as master, password_check(request, user_id):
        found = cases.start_setup(
            user_repo, repo, user_id, password=body.password, master_key=master, label=label
        )
    _no_store(response)
    return SetupOut(secret=found.secret, qr_data_uri=found.qr_data_uri)


@router.post("/enable")
def enable(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: CodeIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    token: SessionToken,
    user_repo: Users,
    session_repo: Sessions,
    repo: TwoFactor,
    audit_repo: Audit,
    settings: AppSettings,
) -> RecoveryCodesOut:
    now = datetime.now(UTC)
    with code_check(request, user_id, settings) as master:
        codes = cases.enable(user_repo, repo, user_id, code=body.code, master_key=master, now=now)
    # Quem já tinha uma sessão (talvez roubada) precisa entrar de novo, agora com o código.
    revoke_sessions_except(session_repo, user_id, token, now)
    audit_repo.record(user_id, "2fa.enabled", "Verificação em duas etapas ligada")
    _no_store(response)
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/disable", status_code=status.HTTP_204_NO_CONTENT)
def disable(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: PasswordCodeIn,
    request: Request,
    user_id: CurrentUserId,
    user_repo: Users,
    repo: TwoFactor,
    audit_repo: Audit,
    settings: AppSettings,
) -> None:
    with code_check(request, user_id, settings) as master, password_check(request, user_id):
        cases.disable(
            user_repo,
            repo,
            user_id,
            password=body.password,
            code=body.code,
            master_key=master,
            now=datetime.now(UTC),
        )
    audit_repo.record(user_id, "2fa.disabled", "Verificação em duas etapas desligada")


@router.post("/recovery-codes")
def new_recovery_codes(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: PasswordCodeIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
    repo: TwoFactor,
    audit_repo: Audit,
    settings: AppSettings,
) -> RecoveryCodesOut:
    with code_check(request, user_id, settings) as master, password_check(request, user_id):
        codes = cases.regenerate_recovery_codes(
            user_repo,
            repo,
            user_id,
            password=body.password,
            code=body.code,
            master_key=master,
            now=datetime.now(UTC),
        )
    audit_repo.record(user_id, "2fa.recovery_codes", "Novos códigos de recuperação gerados")
    _no_store(response)
    return RecoveryCodesOut(recovery_codes=codes)
