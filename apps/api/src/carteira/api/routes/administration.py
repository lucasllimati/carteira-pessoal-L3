"""Administração do servidor (ADR 0033): pessoas, convites, saúde, backups e auditoria.

- Quem não administra recebe **404** em tudo: a tela não revela que existe.
- Quem administra passa por duas travas em todo pedido: verificação em duas etapas ligada e a
  tela liberada **nesta sessão** há menos de 15 minutos (`POST /admin/unlock`, com a senha e o
  código). Vencida, 403 com `code: admin_locked`.
- `GET /monitor` é a central (ADR 0050): os números da telemetria, do banco e do disco.
- Nada daqui lê carteira, lançamento ou Finanças de ninguém.
- Dar ou retirar o acesso e restaurar um backup só pela linha de comando do servidor.
"""

import logging
import platform
import shutil
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira import __version__
from carteira import admin as server
from carteira.adapters import postgres_backup
from carteira.adapters.market_data.b3_http import HEADERS
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.repositories import AuditRepository, InviteRepository
from carteira.adapters.watched_http import WatchedTransport
from carteira.api import maintenance
from carteira.api.deps import (
    SESSION_COOKIE,
    AdminLockedError,
    CurrentUserId,
    DbSession,
    app_settings,
    get_session_factory,
    logged_in_user_id,
    require_web_client,
)
from carteira.api.reauth import confirm_code_if_enabled, password_check
from carteira.application import account, administration, invites, server_monitor
from carteira.application.daily_backup import RUNNING
from carteira.application.key_rotation import KeyRotationError
from carteira.core.backup import BackupError
from carteira.core.config import Settings
from carteira.core.crypto import master_key_ready
from carteira.core.telemetry import TELEMETRY
from carteira.domain.errors import DomainError

logger = logging.getLogger(__name__)


def _no_store(response: Response) -> None:
    """Links de uso único e e-mails: nada daqui fica no cache do navegador."""
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/admin",
    tags=["administração"],
    dependencies=[Depends(require_web_client), Depends(_no_store)],
)
_NOT_FOUND = "Não encontrado."
_LARGEST_TABLES = 8
_REVISION = server_monitor.revision(Path(__file__).parent)  # ao subir: a versão que está rodando
_checking = Lock()
_NEEDS_TWO_FACTOR = "Ligue a verificação em duas etapas em Conta para abrir a Administração."

AppSettings = Annotated[Settings, Depends(app_settings)]
SessionToken = Annotated[str, Cookie(alias=SESSION_COOKIE)]
Factory = Annotated[sessionmaker[Session], Depends(get_session_factory)]


def _access(db: Session, user_id: uuid.UUID, token: str) -> administration.Access:
    found = administration.access_of(server.people_of(db), user_id, token, datetime.now(UTC))
    if found is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    if not found.two_factor:
        raise HTTPException(status.HTTP_403_FORBIDDEN, _NEEDS_TWO_FACTOR)
    return found


def admin_user_id(user_id: CurrentUserId, token: SessionToken, db: DbSession) -> uuid.UUID:
    """Quem administra, com a tela liberada nesta sessão."""
    if _access(db, user_id, token).until is None:
        raise AdminLockedError
    return user_id


AdminId = Annotated[uuid.UUID, Depends(admin_user_id)]


class UnlockIn(BaseModel):
    password: str = Field(max_length=256)
    code: str = Field(min_length=1, max_length=32)


class AccessOut(BaseModel):
    unlocked_until: datetime | None


class DeviceOut(BaseModel):
    device: str | None
    last_seen_at: datetime


class PersonOut(BaseModel):
    id: uuid.UUID
    email: str
    created_at: datetime
    admin: bool
    two_factor: bool
    passkeys: int
    devices: list[DeviceOut]


class InviteOut(BaseModel):
    code: str  # começo do hash: identifica o convite sem abrir nada
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None


class TokenOut(BaseModel):
    """O segredo do link, mostrado uma vez. A web monta o endereço com o `#`."""

    token: str


class EndedOut(BaseModel):
    ended: int


class HealthOut(BaseModel):
    version: str
    database_current: bool  # o banco está na última migração do código
    encryption_ready: bool
    invite_only: bool
    two_factor_required: bool
    backup_configured: bool
    backup_encrypted: bool
    backup_copy_configured: bool
    last_backup_at: datetime | None


class BackupOut(BaseModel):
    last_backup_at: datetime | None
    copied: bool | None  # None = sem segunda cópia configurada


class RouteOut(BaseModel):
    method: str
    route: str
    count: int
    refused: int
    failed: int
    typical_ms: int
    slow_ms: int  # 95% dos pedidos foram mais rápidos que isto
    slowest_ms: int
    last_at: datetime


class ErrorOut(BaseModel):
    at: datetime
    method: str
    route: str
    status: int
    kind: str | None


class HourOut(BaseModel):
    start: datetime
    count: int
    failed: int


class SourceOut(BaseModel):
    host: str
    ok: int
    failed: int
    average_ms: int
    last_ok_at: datetime | None
    last_failure_at: datetime | None
    last_failure: str | None


class JobOut(BaseModel):
    name: str
    every_seconds: int
    running: bool
    last_started_at: datetime | None
    last_finished_at: datetime | None
    failed_with: str | None


class TableOut(BaseModel):
    name: str
    bytes: int


class DatabaseOut(BaseModel):
    version: str
    size_bytes: int
    connections: int
    max_connections: int
    tables: list[TableOut]


class MonitorOut(BaseModel):
    now: datetime
    started_at: datetime
    python: str
    commit: str | None
    updated_at: datetime | None
    disk_free_bytes: int
    disk_total_bytes: int
    routes: list[RouteOut]
    errors: list[ErrorOut]
    hours: list[HourOut]
    sources: list[SourceOut]
    jobs: list[JobOut]
    database: DatabaseOut


class AuditOut(BaseModel):
    email: str
    action: str
    created_at: datetime


@router.get("/access")
def access(user_id: CurrentUserId, token: SessionToken, db: DbSession) -> AccessOut:
    return AccessOut(unlocked_until=_access(db, user_id, token).until)


@router.post("/unlock")
def unlock(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: UnlockIn,
    request: Request,
    user_id: CurrentUserId,
    token: SessionToken,
    db: DbSession,
    settings: AppSettings,
) -> AccessOut:
    """Libera a tela por 15 minutos, só nesta sessão, com a senha e o código do 2FA."""
    _access(db, user_id, token)
    people = server.people_of(db)
    with password_check(request, user_id):
        confirm_code_if_enabled(
            request,
            user_id,
            settings=settings,
            users=people.users,
            repo=people.second,
            code=body.code,
        )
        account.verify_current_password(people.users, user_id, body.password)
    until = administration.unlock(people, user_id, token, datetime.now(UTC))
    logger.info("administration unlocked user_id=%s", user_id)
    return AccessOut(unlocked_until=until)


@router.post("/lock", status_code=status.HTTP_204_NO_CONTENT)
def lock(user_id: AdminId, db: DbSession) -> None:
    administration.lock(server.people_of(db), user_id)


@router.get("/people")
def people(_admin: AdminId, db: DbSession) -> list[PersonOut]:
    return [
        PersonOut(
            id=person.id,
            email=person.email,
            created_at=person.created_at,
            admin=person.is_admin,
            two_factor=person.two_factor,
            passkeys=person.passkeys,
            devices=[
                DeviceOut(device=d.label, last_seen_at=d.last_seen_at) for d in person.devices
            ],
        )
        for person in server.people_of(db).admin.people(datetime.now(UTC))
    ]


def _refused(exc: DomainError) -> HTTPException:
    if isinstance(exc, administration.PersonNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, str(exc))
    return HTTPException(status.HTTP_409_CONFLICT, str(exc))


@router.post("/people/{person_id}/reset-link", status_code=status.HTTP_201_CREATED)
def reset_link(person_id: uuid.UUID, admin_id: AdminId, db: DbSession) -> TokenOut:
    try:
        token = administration.reset_link(
            server.people_of(db), admin_id, person_id, datetime.now(UTC)
        )
    except DomainError as exc:
        raise _refused(exc) from None
    logger.warning("password reset link issued user_id=%s by=%s", person_id, admin_id)
    return TokenOut(token=token)


@router.post("/people/{person_id}/disable-2fa", status_code=status.HTTP_204_NO_CONTENT)
def disable_two_factor(person_id: uuid.UUID, admin_id: AdminId, db: DbSession) -> None:
    try:
        administration.disable_two_factor(server.people_of(db), admin_id, person_id)
    except DomainError as exc:
        raise _refused(exc) from None
    logger.warning("two factor disabled user_id=%s by=%s", person_id, admin_id)


@router.post("/people/{person_id}/end-sessions")
def end_sessions(person_id: uuid.UUID, admin_id: AdminId, db: DbSession) -> EndedOut:
    try:
        ended = administration.end_sessions(server.people_of(db), admin_id, person_id)
    except DomainError as exc:
        raise _refused(exc) from None
    logger.warning("sessions ended user_id=%s by=%s", person_id, admin_id)
    return EndedOut(ended=ended)


@router.get("/invites")
def list_invites(_admin: AdminId, db: DbSession) -> list[InviteOut]:
    return [
        InviteOut(
            code=row.token_hash[:12],
            created_at=row.created_at,
            expires_at=row.expires_at,
            used_at=row.used_at,
        )
        for row in InviteRepository(db).list_all()
    ]


@router.post("/invites", status_code=status.HTTP_201_CREATED)
def create_invite(admin_id: AdminId, db: DbSession) -> TokenOut:
    token = invites.create_invite(InviteRepository(db), now=datetime.now(UTC))
    AuditRepository(db).record(admin_id, "admin.invite_created", "Convite de cadastro criado")
    logger.info("invite issued by=%s", admin_id)
    return TokenOut(token=token)


@router.delete("/invites/{code}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(code: str, admin_id: AdminId, db: DbSession) -> None:
    try:
        invites.revoke_invite(InviteRepository(db), code)
    except invites.InviteRevocationError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    AuditRepository(db).record(admin_id, "admin.invite_revoked", "Convite de cadastro cancelado")


def _last_backup(settings: Settings) -> datetime | None:
    if not settings.backup_dir:
        return None
    return postgres_backup.latest(Path(settings.backup_dir), now=datetime.now(UTC))


@router.get("/health")
def health(_admin: AdminId, db: DbSession, settings: AppSettings) -> HealthOut:
    """O estado do servidor, sem caminho de pasta nem chave."""
    return HealthOut(
        version=__version__,
        database_current=server.people_of(db).admin.migration() == server.current_migration(),
        encryption_ready=master_key_ready(settings.app_master_key.get_secret_value()),
        invite_only=not settings.allow_registration or settings.is_protected_env,
        two_factor_required=settings.two_factor_required,
        backup_configured=bool(settings.backup_dir),
        backup_encrypted=bool(settings.backup_age_recipient),
        backup_copy_configured=bool(settings.backup_copy_dir),
        last_backup_at=_last_backup(settings),
    )


def admin_before_long_work(
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    token: SessionToken,
    factory: Factory,
) -> uuid.UUID:
    """Como `admin_user_id`, mas devolve a conexão antes da rota (o backup demora)."""
    with transaction(factory) as db:
        return admin_user_id(user_id, token, db)


@router.post("/backup")
def backup(
    admin_id: Annotated[uuid.UUID, Depends(admin_before_long_work)],
    factory: Factory,
    settings: AppSettings,
) -> BackupOut:
    """Um backup cifrado agora, igual ao do comando `backup`. Um de cada vez."""
    if not RUNNING.acquire(blocking=False):
        raise HTTPException(status.HTTP_409_CONFLICT, "Já há um backup em andamento.")
    try:
        server.check_hash_key(factory, settings)
        now = datetime.now(UTC)
        written, _ = server.run_backup(settings, container=None, now=now)
        copied = server.run_copy(settings, written, now=now)
    except (BackupError, KeyRotationError) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    except OSError as exc:
        logger.warning("backup failed error=%s", type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Não deu para gravar o backup. Confira a pasta e o espaço em disco.",
        ) from None
    finally:
        RUNNING.release()
    with transaction(factory) as db:
        AuditRepository(db).record(admin_id, "admin.backup", "Backup feito pela Administração")
    return BackupOut(
        last_backup_at=_last_backup(settings), copied=None if copied is None else not copied.failed
    )


@router.get("/monitor")
def monitor(_admin: AdminId, db: DbSession) -> MonitorOut:
    """Pedidos, erros, fontes, tarefas, banco e disco, sem nada de quem usa o app (ADR 0050)."""
    seen = TELEMETRY.snapshot()
    disk = shutil.disk_usage(Path.cwd())
    database = server.people_of(db).admin.database(_LARGEST_TABLES)
    return MonitorOut(
        now=datetime.now(UTC),
        started_at=seen.started_at,
        python=platform.python_version(),
        commit=_REVISION.commit if _REVISION else None,
        updated_at=_REVISION.updated_at if _REVISION else None,
        disk_free_bytes=disk.free,
        disk_total_bytes=disk.total,
        routes=[
            RouteOut(
                method=r.method,
                route=r.route,
                count=r.count,
                refused=r.refused,
                failed=r.failed,
                typical_ms=round(r.percentile(0.5)),
                slow_ms=round(r.percentile(0.95)),
                slowest_ms=round(r.slowest_ms),
                last_at=r.last_at or seen.started_at,
            )
            for r in seen.routes
        ],
        errors=[ErrorOut(**asdict(e)) for e in seen.errors],
        hours=[HourOut(**asdict(h)) for h in seen.hours],
        sources=[
            SourceOut(
                host=s.host,
                ok=s.ok,
                failed=s.failed,
                average_ms=round(s.total_ms / max(s.ok + s.failed, 1)),
                last_ok_at=s.last_ok_at,
                last_failure_at=s.last_failure_at,
                last_failure=s.last_failure,
            )
            for s in seen.sources
        ],
        jobs=[JobOut(**asdict(j)) for j in seen.jobs],
        database=DatabaseOut(
            version=database.version,
            size_bytes=database.size_bytes,
            connections=database.connections,
            max_connections=database.max_connections,
            tables=[TableOut(name=name, bytes=size) for name, size in database.tables],
        ),
    )


def source_client() -> httpx.Client:
    return httpx.Client(
        headers=HEADERS,
        timeout=5.0,
        follow_redirects=False,
        trust_env=False,
        transport=WatchedTransport(knocking=True),
    )


@router.post("/sources/check", status_code=status.HTTP_204_NO_CONTENT)
def check_sources(
    _admin: Annotated[uuid.UUID, Depends(admin_before_long_work)],
) -> None:
    """Pergunta a cada fonte pública se está no ar. Não envia nada da pessoa."""
    if not _checking.acquire(blocking=False):
        raise HTTPException(status.HTTP_409_CONFLICT, "O teste já está em andamento.")
    try:
        server_monitor.check_sources(source_client)
    finally:
        _checking.release()


@router.post("/jobs/{name}/run", status_code=status.HTTP_204_NO_CONTENT)
def run_job(
    name: Literal["cleanup", "notices"],
    admin_id: Annotated[uuid.UUID, Depends(admin_before_long_work)],
    factory: Factory,
    settings: AppSettings,
) -> None:
    """Roda agora uma tarefa automática. O backup tem o botão próprio."""
    jobs = maintenance.jobs_of(
        lambda: factory, audit_days=settings.audit_retention_days, settings=settings
    )
    try:
        TELEMETRY.run_job(name, jobs[name][0])
    except Exception as exc:
        logger.warning("job failed name=%s error=%s", name, type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "A tarefa falhou. Veja o motivo na lista."
        ) from None
    with transaction(factory) as db:
        AuditRepository(db).record(admin_id, "admin.job_run", "Tarefa automática rodada agora")


@router.get("/audit")
def audit(_admin: AdminId, db: DbSession) -> list[AuditOut]:
    """As últimas ações de acesso (entradas, senhas, aparelhos), sem nada financeiro."""
    return [
        AuditOut(email=email, action=action, created_at=at)
        for email, action, at in administration.recent_access(server.people_of(db))
    ]
