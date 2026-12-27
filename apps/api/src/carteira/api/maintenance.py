"""Tarefas periódicas da API, ligadas ao ciclo de vida (lifespan) do app.

A limpeza do que venceu na autenticação e da auditoria fora da retenção
(`AUDIT_RETENTION_DAYS`, padrão 730), a cada `AUTH_CLEANUP_INTERVAL_MINUTES` (0 desliga).
Roda uma vez ao subir e depois no intervalo, numa thread para não travar o event loop.
Com vários processos (workers), cada um roda a sua: o DELETE é idempotente.

Os avisos no celular (ADR 0038) andam junto: a cada 15 minutos vê quem ainda não foi
conferido no dia, das 9h em diante. Sem aparelho ligado, é uma consulta só.

O backup do dia (`application/daily_backup.py`) só roda com a pasta e a chave configuradas.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from carteira import admin as server
from carteira.adapters import postgres_backup
from carteira.adapters.persistence.db import transaction
from carteira.api.deps import get_session_factory, local_now, ptax_provider
from carteira.api.routes import (
    corporate_events,
    finance_bank,
    income,
    market,
    phone_notices,
    portfolio,
)
from carteira.application import daily_backup, maintenance
from carteira.application import phone_notices as notices
from carteira.application.event_search import Feeds
from carteira.application.maintenance import PurgeResult
from carteira.core.config import Settings
from carteira.core.crypto import master_key_ready

logger = logging.getLogger(__name__)
_NOTICES_SECONDS = 15 * 60
_BACKUP_SECONDS = 30 * 60


def purge_expired_auth(
    factory: sessionmaker[Session], *, audit_days: int, now: datetime | None = None
) -> PurgeResult:
    """Uma rodada da limpeza, na própria transação. Loga só as contagens."""
    with transaction(factory) as session:
        result = maintenance.purge_expired(
            session, now or datetime.now(UTC), audit_keep=timedelta(days=audit_days)
        )
    logger.info(
        "expired auth purged sessions=%d challenges=%d resets=%d invites=%d "
        "audit_events=%d trash=%d",
        result.sessions,
        result.challenges,
        result.resets,
        result.invites,
        result.audit_events,
        result.trash,
    )
    return result


def send_phone_notices(factory: sessionmaker[Session], settings: Settings) -> int:
    """Uma rodada dos avisos no celular; sem a chave do servidor não há o que assinar."""
    if not master_key_ready(settings.hash_key):
        return 0
    now = local_now(settings)
    backup = None
    if settings.backup_dir:
        last = postgres_backup.latest(Path(settings.backup_dir), now=datetime.now(UTC))
        backup = notices.backup_notice(last, now)
    return notices.run(
        factory,
        phone_notices.push_sender(settings.hash_key),
        notices.Prices(
            quotes=portfolio.get_quote_provider(),
            funds=market.get_fund_report_provider(),
            companies=market.get_company_report_provider(),
            dollar=ptax_provider(settings),
            events=Feeds(
                income.get_income_provider(),
                corporate_events.get_split_provider(),
                corporate_events.get_bonus_provider(),
            ),
        ),
        settings.keys,
        now,
        backup=backup,
        banks=finance_bank.get_bank_source(),
    )


def back_up_today(factory: sessionmaker[Session], settings: Settings) -> bool:
    """O backup do dia, se configurado e ainda não feito. Sem a chave, nada é gravado."""
    if not settings.backup_dir or not settings.backup_age_recipient:
        return False
    now = datetime.now(UTC)

    def backup() -> None:
        server.check_hash_key(factory, settings)
        written, _ = server.run_backup(settings, container=None, now=now)
        server.run_copy(settings, written, now=now)

    last = postgres_backup.latest(Path(settings.backup_dir), now=now)
    return daily_backup.run_if_due(last, now, backup)


async def run_every(
    job: Callable[[], object], *, interval_seconds: float, stop: asyncio.Event
) -> None:
    """Roda `job` já e depois a cada intervalo até `stop`. Uma falha (banco parado) não
    derruba o laço; o log leva só o tipo do erro, nunca a mensagem (pode ter dados)."""
    while not stop.is_set():
        try:
            await asyncio.to_thread(job)
        except Exception as exc:  # a próxima rodada tenta de novo
            logger.warning("periodic job failed error=%s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue


def lifespan_for(
    interval_minutes: int, *, audit_days: int, settings: Settings
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Lifespan que liga a limpeza periódica. Usa a fábrica de sessões do app (inclusive a
    trocada pelos testes em `dependency_overrides`)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if interval_minutes <= 0:
            # Sem a tarefa, a retenção da auditoria (D3) só roda no `admin cleanup`.
            logger.warning("periodic cleanup disabled: run admin cleanup for audit retention")
            yield
            return
        provider = app.dependency_overrides.get(get_session_factory, get_session_factory)
        stop = asyncio.Event()
        tasks = [
            asyncio.create_task(run_every(job, interval_seconds=seconds, stop=stop))
            for job, seconds in (
                (
                    lambda: purge_expired_auth(provider(), audit_days=audit_days),
                    interval_minutes * 60,
                ),
                (lambda: send_phone_notices(provider(), settings), _NOTICES_SECONDS),
                (lambda: back_up_today(provider(), settings), _BACKUP_SECONDS),
            )
        ]
        try:
            yield
        finally:
            stop.set()
            await asyncio.gather(*tasks)

    return lifespan
