"""Limpeza do que venceu na autenticação e não serve mais para nada.

Roda numa tarefa periódica da API (`carteira.api.maintenance`) e no comando
`python -m carteira.admin cleanup`. Só apaga linhas vencidas ou usadas, de todas as pessoas:
nenhuma delas dá acesso a nada depois do vencimento, e repetir é seguro.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from carteira.adapters.persistence.repositories import (
    InviteRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
)

# Convites usados ou vencidos ficam um mês, para o `invite-list` ainda mostrar o recente.
INVITE_KEEP = timedelta(days=30)


@dataclass(frozen=True, slots=True)
class PurgeResult:
    sessions: int
    challenges: int
    resets: int
    invites: int


def purge_expired(session: Session, now: datetime) -> PurgeResult:
    """Apaga sessões, desafios do 2FA e links de redefinição vencidos e convites antigos.

    Desafios antes de sessões: a mesma ordem do segundo passo do login (`two_factor`), para
    as duas transações nunca esperarem uma pela outra (deadlock)."""
    challenges = TwoFactorRepository(session).remove_expired_challenges(now)
    sessions = SessionRepository(session).remove_expired(now)
    return PurgeResult(
        sessions=sessions,
        challenges=challenges,
        resets=PasswordResetRepository(session).remove_expired(now),
        invites=InviteRepository(session).remove_old(now - INVITE_KEEP),
    )
