"""Conta e privacidade (LGPD): exportar dados, sair dos outros dispositivos e apagar a conta.

Sem id na URL: tudo vale só para o usuário da sessão. Todas as rotas exigem o header
anti-CSRF, inclusive o GET de exportação (outro site não dispara o download por navegação).
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    LedgerRepository,
    SessionRepository,
    UserRepository,
)
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    ledger,
    require_web_client,
    sessions,
    users,
)
from carteira.api.throttle import MAX_FAILURES, LoginThrottle
from carteira.application import account
from carteira.core.security import HashingBusyError

router = APIRouter(prefix="/account", tags=["account"], dependencies=[Depends(require_web_client)])

Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
Ledger = Annotated[LedgerRepository, Depends(ledger)]
# `current_user_id` já garantiu que o cookie existe e é válido.
SessionToken = Annotated[str, Cookie(alias=SESSION_COOKIE)]


class RevokeOut(BaseModel):
    revoked: int


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=256)
    confirmation: str = Field(max_length=32)


@router.get("/export")
def export(
    user_id: CurrentUserId,
    token: SessionToken,
    user_repo: Users,
    session_repo: Sessions,
    ledger_repo: Ledger,
) -> JSONResponse:
    now = datetime.now(UTC)
    data = account.export_data(
        user_repo, session_repo, ledger_repo, user_id=user_id, current_token=token, now=now
    )
    file_name = f"carteira-export-{now.date().isoformat()}.json"
    return JSONResponse(
        data,
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/sessions/revoke-others")
def revoke_others(user_id: CurrentUserId, token: SessionToken, session_repo: Sessions) -> RevokeOut:
    return RevokeOut(revoked=account.revoke_other_sessions(session_repo, user_id, token))


@router.post("/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    body: DeleteAccountIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
) -> None:
    try:
        account.check_delete_confirmation(body.confirmation)
    except account.ConfirmationMismatchError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    # Senha conferida de novo: limite próprio para não virar oráculo de senha.
    throttle: LoginThrottle = request.app.state.login_throttle
    if not throttle.attempt([f"delete:{user_id}"], MAX_FAILURES):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Aguarde alguns minutos e tente de novo.",
        )
    try:
        account.delete_account(user_repo, user_id, body.password, body.confirmation)
    except account.WrongPasswordError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Serviço ocupado. Tente de novo em instantes."
        ) from None
    response.delete_cookie(SESSION_COOKIE, path="/")
