"""Limpeza do que venceu na autenticação e da auditoria fora da retenção.

Roda numa tarefa periódica da API (`carteira.api.maintenance`) e no comando
`python -m carteira.admin cleanup`. Só apaga linhas vencidas ou usadas, de todas as pessoas:
nenhuma delas dá acesso a nada depois do vencimento, e repetir é seguro. A auditoria
(`audit_events`) fica `AUDIT_RETENTION_DAYS` dias (D3: 2 anos) e depois sai. A lixeira
(`deleted_items`) guarda por 30 dias.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    InviteRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
)
from carteira.adapters.persistence.trash import TrashRepository

TRASH_KEEP = timedelta(days=30)  # o mesmo prazo de `trash.KEEP`
# Convites usados ou vencidos ficam um mês, para o `invite-list` ainda mostrar o recente.
INVITE_KEEP = timedelta(days=30)


@dataclass(frozen=True, slots=True)
class PurgeResult:
    sessions: int
    challenges: int
    resets: int
    invites: int
    audit_events: int
    trash: int


def purge_expired(session: Session, now: datetime, *, audit_keep: timedelta) -> PurgeResult:
    """Apaga sessões, desafios do 2FA e das passkeys e links de redefinição vencidos,
    convites antigos e a auditoria de antes de `now - audit_keep`.

    Desafios antes de sessões: a mesma ordem do segundo passo do login (`two_factor`), para
    as duas transações nunca esperarem uma pela outra (deadlock)."""
    challenges = TwoFactorRepository(session).remove_expired_challenges(now)
    challenges += PasskeyRepository(session).remove_expired_challenges(now)
    sessions = SessionRepository(session).remove_expired(now)
    return PurgeResult(
        sessions=sessions,
        challenges=challenges,
        resets=PasswordResetRepository(session).remove_expired(now),
        invites=InviteRepository(session).remove_old(now - INVITE_KEEP),
        audit_events=AuditRepository(session).remove_older_than(now - audit_keep),
        trash=TrashRepository(session).remove_older_than(now - TRASH_KEEP),
    )
