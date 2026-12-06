"""Convite de uso único para abrir uma conta (cadastro fechado fora do local).

Emitido por quem administra o servidor (`python -m carteira.admin invite`); só o SHA-256 do
token é gravado. O convite vale 7 dias e é gasto no cadastro.
"""

from datetime import datetime, timedelta

from carteira.adapters.persistence.repositories import InviteRepository
from carteira.core.security import hash_token, new_session_token
from carteira.domain.errors import DomainError

INVITE_TTL = timedelta(days=7)


def create_invite(invites: InviteRepository, *, now: datetime) -> str:
    """Grava um convite novo e devolve o token (aparece só aqui)."""
    token = new_session_token()
    invites.add(hash_token(token), now + INVITE_TTL)
    return token


def spend_invite(invites: InviteRepository, token: str, *, now: datetime) -> bool:
    return invites.consume(hash_token(token), now)


MIN_PREFIX = 6


class InviteRevocationError(DomainError):
    """O prefixo não aponta para exatamente um convite pendente."""


def revoke_invite(invites: InviteRepository, prefix: str) -> None:
    """Cancela um convite pendente pelo começo do código mostrado em `invite-list`."""
    wanted = prefix.strip().lower()
    if len(wanted) < MIN_PREFIX or not all(c in "0123456789abcdef" for c in wanted):
        raise InviteRevocationError(f"Informe pelo menos {MIN_PREFIX} caracteres do código.")
    found = invites.revoke(wanted)
    if found == 0:
        raise InviteRevocationError("Nenhum convite pendente com esse código.")
    if found > 1:
        raise InviteRevocationError("Mais de um convite casa com esse código: use mais caracteres.")
