"""Conta e privacidade (LGPD): exportar dados, sair dos outros dispositivos e apagar a conta.

Sem id na URL: tudo vale só para o usuário da sessão. Todas as rotas exigem o header
anti-CSRF, inclusive o GET de exportação (outro site não dispara o download por navegação).
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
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


logger = logging.getLogger(__name__)


class RevokeIn(BaseModel):
    password: str = Field(max_length=256)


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


@contextmanager
def _password_check(request: Request, user_id: uuid.UUID) -> Iterator[None]:
    """Senha pedida de novo: 5 tentativas por usuário em 15 min, somando revoke e delete.

    Usa o limitador de reautenticação (separado do login), então a rota não vira
    oráculo de senha nem com um flood de logins tentando descartar o contador.
    """
    throttle: LoginThrottle = request.app.state.reauth_throttle
    if not throttle.attempt({f"reauth:{user_id}": MAX_FAILURES}):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Muitas tentativas. Aguarde alguns minutos e tente de novo.",
        )
    try:
        yield
    except account.WrongPasswordError as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from None
    except HashingBusyError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Serviço ocupado. Tente de novo em instantes."
        ) from None


@router.post("/sessions/revoke-others")
def revoke_others(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: RevokeIn,
    request: Request,
    user_id: CurrentUserId,
    token: SessionToken,
    user_repo: Users,
    session_repo: Sessions,
) -> RevokeOut:
    with _password_check(request, user_id):
        revoked = account.revoke_other_sessions(
            user_repo,
            session_repo,
            user_id=user_id,
            current_token=token,
            password=body.password,
            now=datetime.now(UTC),
        )
    logger.info("other sessions revoked user_id=%s count=%s", user_id, revoked)
    return RevokeOut(revoked=revoked)


@router.post("/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: DeleteAccountIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
    ledger_repo: Ledger,
) -> None:
    try:
        account.check_delete_confirmation(body.confirmation)
    except account.ConfirmationMismatchError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    with _password_check(request, user_id):
        account.delete_account(
            user_repo,
            ledger_repo,
            user_id=user_id,
            password=body.password,
            confirmation=body.confirmation,
        )
    logger.info("account deleted user_id=%s", user_id)
    response.delete_cookie(SESSION_COOKIE, path="/")
