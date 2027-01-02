"""Conta e privacidade (LGPD): exportar dados, sair dos outros dispositivos e apagar a conta.

Sem id na URL: tudo vale só para o usuário da sessão. Todas as rotas exigem o header
anti-CSRF. A exportação é um POST com a senha (e o código, com 2FA): outro site não a
dispara por navegação e o cookie roubado, sozinho, não baixa os dados.
"""

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from carteira.adapters import postgres_backup
from carteira.adapters.persistence.basket import BasketRepository
from carteira.adapters.persistence.fgts import FgtsRepository
from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.notices import NoticeMarkRepository
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.phones import PhoneRepository
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.price_alerts import PriceAlertRepository
from carteira.adapters.persistence.reasons import PurchaseReasonRepository
from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetGoalRepository,
    AssetGroupRepository,
    AssetProfileRepository,
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    BrokerageNoteRepository,
    ConcentrationRepository,
    ContributionPlanRepository,
    CorporateEventRepository,
    DollarConversionRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    LendingRepository,
    PasswordResetRepository,
    RebalanceRepository,
    ReserveRepository,
    SessionRepository,
    SubscriptionRightsRepository,
    TaxRepository,
    TickerAliasRepository,
    TwoFactorRepository,
    UserRepository,
    WatchlistRepository,
)
from carteira.adapters.persistence.shares import ShareRepository
from carteira.adapters.persistence.trash import TrashRepository
from carteira.api.cookies import set_session_cookie
from carteira.api.deps import (
    SESSION_COOKIE,
    CurrentUserId,
    DbSession,
    app_settings,
    audit,
    passkeys,
    password_resets,
    person_ledger,
    require_web_client,
    sessions,
    two_factor,
    users,
)
from carteira.api.reauth import confirm_code_if_enabled, password_check
from carteira.application import account, passwords
from carteira.application.finance.context import Finance
from carteira.application.finance.export import export_finance
from carteira.application.trash import Trash, export_trash
from carteira.core import plural
from carteira.core.config import Settings
from carteira.core.crypto import DecryptionError, master_key_ready
from carteira.core.security import WeakPasswordError, hash_token

router = APIRouter(prefix="/account", tags=["account"], dependencies=[Depends(require_web_client)])

Users = Annotated[UserRepository, Depends(users)]
Sessions = Annotated[SessionRepository, Depends(sessions)]
Ledger = Annotated[LedgerRepository, Depends(person_ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
TwoFactor = Annotated[TwoFactorRepository, Depends(two_factor)]
Resets = Annotated[PasswordResetRepository, Depends(password_resets)]
Passkeys = Annotated[PasskeyRepository, Depends(passkeys)]
AppSettings = Annotated[Settings, Depends(app_settings)]
# `current_user_id` já garantiu que o cookie existe e é válido.
SessionToken = Annotated[str, Cookie(alias=SESSION_COOKIE)]


logger = logging.getLogger(__name__)


class RevokeIn(BaseModel):
    password: str = Field(max_length=256)
    # Obrigatório só com o 2FA ligado (código do aplicativo ou de recuperação).
    code: str | None = Field(default=None, max_length=32)


class RevokeOut(BaseModel):
    revoked: int


class SessionOut(BaseModel):
    id: uuid.UUID
    # Rótulo de lista fixa ("Chrome no Windows"); nulo quando não deu para saber.
    device: str | None
    created_at: datetime
    # Com até uma hora de atraso (o uso é anotado no máximo uma vez por hora).
    last_seen_at: datetime
    expires_at: datetime
    current: bool


class ActivityOut(BaseModel):
    id: uuid.UUID
    action: str
    detail: str
    created_at: datetime


def _account_data(user_repo: Users, session_repo: Sessions, db: DbSession) -> account.AccountData:
    # Todos na mesma sessão (transação) da requisição.
    return account.AccountData(
        users=user_repo,
        sessions=session_repo,
        ledger=LedgerRepository(db, None),
        income=IncomeRepository(db, None),
        notes=BrokerageNoteRepository(db, None),
        lending=LendingRepository(db, None),
        asset_goals=AssetGoalRepository(db, None),
        contribution_plans=ContributionPlanRepository(db, None),
        dollar_conversions=DollarConversionRepository(db, None),
        shares=ShareRepository(db),
        assets=AssetRepository(db),
        allocation=AllocationRepository(db, None),
        audit=AuditRepository(db),
        events=CorporateEventRepository(db, None),
        holdings=HoldingRepository(db, None),
        reserve=ReserveRepository(db),
        asset_settings=AssetSettingsRepository(db, None),
        watchlist=WatchlistRepository(db),
        notices=NoticeMarkRepository(db),
        tax=TaxRepository(db),
        concentration=ConcentrationRepository(db),
        rebalance=RebalanceRepository(db),
        passkeys=PasskeyRepository(db),
        phones=PhoneRepository(db),
        reasons=PurchaseReasonRepository(db),
        basket=BasketRepository(db),
        price_alerts=PriceAlertRepository(db),
        fgts=FgtsRepository(db),
        two_factor=TwoFactorRepository(db),
        portfolios=PortfolioRepository(db),
        profiles=AssetProfileRepository(db),
        aliases=TickerAliasRepository(db),
        groups=AssetGroupRepository(db),
        rights=SubscriptionRightsRepository(db, None),
    )


AccountRepos = Annotated[account.AccountData, Depends(_account_data)]


class ChangePasswordIn(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(max_length=256)
    code: str | None = Field(default=None, max_length=32)


class ExportIn(BaseModel):
    password: str = Field(max_length=256)
    code: str | None = Field(default=None, max_length=32)


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=256)
    confirmation: str = Field(max_length=32)
    code: str | None = Field(default=None, max_length=32)


class BackupStatusOut(BaseModel):
    """Se há pasta de backup configurada e quando foi o último. Nunca o caminho."""

    configured: bool
    last_at: datetime | None


@router.get("/backup-status")
def backup_status(_user: CurrentUserId, settings: AppSettings) -> BackupStatusOut:
    if not settings.backup_dir:
        return BackupStatusOut(configured=False, last_at=None)
    last = postgres_backup.latest(Path(settings.backup_dir), now=datetime.now(UTC))
    return BackupStatusOut(configured=True, last_at=last)


@router.post("/export")
def export(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ExportIn,
    request: Request,
    user_id: CurrentUserId,
    token: SessionToken,
    repos: AccountRepos,
    db: DbSession,
    audit_repo: Audit,
    second_repo: TwoFactor,
    settings: AppSettings,
) -> JSONResponse:
    """Todos os dados da pessoa. É POST de propósito: pede a senha (e o código, com 2FA),
    porque um cookie roubado sozinho não pode levar tudo, com as Finanças decifradas."""
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=repos.users,
            repo=second_repo,
            code=body.code,
        )
        account.verify_current_password(repos.users, user_id, body.password)
    now = datetime.now(UTC)
    data = account.export_data(repos, user_id=user_id, current_token=token, now=now)
    # Finanças (ADR 0014) sai decifrada para a própria pessoa; sem a chave mestra não há
    # como ter dado de Finanças (criar exige a chave), então a seção fica nula.
    key = settings.app_master_key.get_secret_value()
    data["finance"] = data["trash"] = None
    if master_key_ready(key):
        fin = Finance(FinanceRepository(db), repos.users, audit_repo, settings.keys, user_id)
        try:
            data["finance"] = export_finance(fin)
            trash = Trash(
                TrashRepository(db), fin, lambda portfolio: LedgerRepository(db, portfolio)
            )
            data["trash"] = export_trash(trash, now)
        except DecryptionError:
            # Chave mestra trocada: o resto da exportação sai; Finanças avisa o motivo.
            data["finance"] = {"error": "A chave de cifra do servidor mudou: Finanças não abre."}
    file_name = f"carteira-export-{now.date().isoformat()}.json"
    logger.info("account exported user_id=%s", user_id)
    audit_repo.record(user_id, "account.exported", "Dados da conta baixados (LGPD)")
    return JSONResponse(
        data,
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/sessions")
def list_sessions(
    user_id: CurrentUserId, token: SessionToken, session_repo: Sessions
) -> list[SessionOut]:
    """Aparelhos com a conta aberta, do uso mais recente ao mais antigo."""
    current = hash_token(token)
    return [
        SessionOut(
            id=row.id,
            device=row.device,
            created_at=row.created_at,
            last_seen_at=row.last_seen_at,
            expires_at=row.expires_at,
            current=row.token_hash == current,
        )
        for row in session_repo.list_active(user_id, datetime.now(UTC))
    ]


@router.post("/sessions/{session_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke_one(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    session_id: uuid.UUID,
    body: RevokeIn,
    request: Request,
    user_id: CurrentUserId,
    token: SessionToken,
    user_repo: Users,
    session_repo: Sessions,
    audit_repo: Audit,
    second_repo: TwoFactor,
    settings: AppSettings,
) -> None:
    """Desconecta um aparelho. Pede a senha (e o código) como "sair dos outros": só o cookie
    roubado não basta para expulsar o dono. Sessão alheia, encerrada ou a atual: 404."""
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=user_repo,
            repo=second_repo,
            code=body.code,
        )
        removed = account.revoke_one_session(
            user_repo,
            session_repo,
            user_id=user_id,
            session_id=session_id,
            current_token=token,
            password=body.password,
        )
    if not removed:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Aparelho não encontrado.")
    logger.info("session revoked user_id=%s", user_id)
    audit_repo.record(user_id, "sessions.revoked", "1 sessão encerrada")


@router.post("/sessions/revoke-others")
def revoke_others(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: RevokeIn,
    request: Request,
    user_id: CurrentUserId,
    token: SessionToken,
    user_repo: Users,
    session_repo: Sessions,
    audit_repo: Audit,
    second_repo: TwoFactor,
    passkey_repo: Passkeys,
    settings: AppSettings,
) -> RevokeOut:
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=user_repo,
            repo=second_repo,
            code=body.code,
        )
        revoked = account.revoke_other_sessions(
            user_repo,
            session_repo,
            user_id=user_id,
            current_token=token,
            password=body.password,
            now=datetime.now(UTC),
        )
    # Um cadastro de passkey aberto noutro aparelho também cai (as passkeys ficam na lista).
    passkey_repo.remove_challenges_for(user_id)
    logger.info("other sessions revoked user_id=%s count=%s", user_id, revoked)
    audit_repo.record(
        user_id,
        "sessions.revoked",
        f"{plural.count(revoked, 'sessão', 'sessões')} "
        f"{plural.pick(revoked, 'encerrada', 'encerradas')}",
    )
    return RevokeOut(revoked=revoked)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ChangePasswordIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
    session_repo: Sessions,
    audit_repo: Audit,
    second_repo: TwoFactor,
    reset_repo: Resets,
    passkey_repo: Passkeys,
    settings: AppSettings,
) -> None:
    """Troca a senha: pede a atual (e o código, com 2FA), encerra os outros aparelhos e
    troca o cookie deste por um novo. A senha nova é conferida antes: senha fraca não
    gasta o limitador de reautenticação (compartilhado com as outras ações sensíveis)."""
    try:
        passwords.check_new_password(body.new_password)
    except WeakPasswordError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=user_repo,
            repo=second_repo,
            code=body.code,
        )
        try:
            token = passwords.change_password(
                passwords.Access(user_repo, session_repo, second_repo, reset_repo, passkey_repo),
                user_id=user_id,
                current_password=body.current_password,
                new_password=body.new_password,
                now=datetime.now(UTC),
            )
        except (WeakPasswordError, passwords.SamePasswordError) as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    logger.info("password changed user_id=%s", user_id)
    audit_repo.record(user_id, "password.changed", "Senha trocada; os outros aparelhos saíram")
    set_session_cookie(request, response, token, settings)


@router.post("/delete", status_code=status.HTTP_204_NO_CONTENT)
def delete(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: DeleteAccountIn,
    request: Request,
    response: Response,
    user_id: CurrentUserId,
    user_repo: Users,
    ledger_repo: Ledger,
    second_repo: TwoFactor,
    settings: AppSettings,
) -> None:
    try:
        account.check_delete_confirmation(body.confirmation)
    except account.ConfirmationMismatchError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=user_repo,
            repo=second_repo,
            code=body.code,
        )
        account.delete_account(
            user_repo,
            ledger_repo,
            user_id=user_id,
            password=body.password,
            confirmation=body.confirmation,
        )
    logger.info("account deleted user_id=%s", user_id)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/activity")
def activity(user_id: CurrentUserId, audit_repo: Audit) -> list[ActivityOut]:
    """O que mudou na conta (mais recente primeiro): importações, lançamentos, metas..."""
    return [
        ActivityOut(id=row.id, action=row.action, detail=row.detail, created_at=row.created_at)
        for row in audit_repo.recent(user_id)
    ]
