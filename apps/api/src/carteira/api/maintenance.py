"""Tarefas periódicas da API, ligadas ao ciclo de vida (lifespan) do app.

A limpeza do que venceu na autenticação e da auditoria fora da retenção
(`AUDIT_RETENTION_DAYS`, padrão 730), a cada `AUTH_CLEANUP_INTERVAL_MINUTES` (0 desliga).
Roda uma vez ao subir e depois no intervalo, numa thread para não travar o event loop.
Com vários processos (workers), cada um roda a sua: o DELETE é idempotente.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.api.deps import get_session_factory
from carteira.application import maintenance
from carteira.application.maintenance import PurgeResult

logger = logging.getLogger(__name__)


def purge_expired_auth(
    factory: sessionmaker[Session], *, audit_days: int, now: datetime | None = None
) -> PurgeResult:
    """Uma rodada da limpeza, na própria transação. Loga só as contagens."""
    with transaction(factory) as session:
        result = maintenance.purge_expired(
            session, now or datetime.now(UTC), audit_keep=timedelta(days=audit_days)
        )
    logger.info(
        "expired auth purged sessions=%d challenges=%d resets=%d invites=%d audit_events=%d",
        result.sessions,
        result.challenges,
        result.resets,
        result.invites,
        result.audit_events,
    )
    return result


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
    interval_minutes: int, *, audit_days: int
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
        task = asyncio.create_task(
            run_every(
                lambda: purge_expired_auth(provider(), audit_days=audit_days),
                interval_seconds=interval_minutes * 60,
                stop=stop,
            )
        )
        try:
            yield
        finally:
            stop.set()
            await task

    return lifespan
