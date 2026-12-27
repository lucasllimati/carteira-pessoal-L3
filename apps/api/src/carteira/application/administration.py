"""Administração do servidor (ADR 0033): quem usa o app e como entra, nunca os dados de cada um.

- **Administrador** é uma marca na conta, posta só pela linha de comando do servidor
  (`grant_admin`, `revoke_admin`); nenhuma rota a muda. Exige a verificação em duas etapas.
- A tela fica **trancada**: `unlock` libera por `ADMIN_WINDOW`, só na sessão que confirmou a
  senha e o código. `access_of` é conferido em todo pedido.
- Link de senha e desligar o 2FA pela tela só valem para quem **não** é administrador: uma
  sessão roubada não toma a conta de quem administra. Para essas, o comando no servidor.
- Tudo fica na atividade da pessoa afetada **e** na de quem administra; esta não guarda o
  e-mail da outra pessoa (a linha sobreviveria à exclusão da conta dela).
- A auditoria daqui mostra só ações de acesso (`ACCESS_ACTIONS`), sem o detalhe gravado: as
  outras citam ativos e lançamentos.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from carteira.adapters.persistence.administration import AdminRepository, PersonRow
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.application import passwords, two_factor
from carteira.application.auth import normalize_email
from carteira.core import plural
from carteira.core.security import hash_token
from carteira.domain.errors import DomainError

ADMIN_WINDOW = timedelta(minutes=15)
AUDIT_LIMIT = 100
# Só o que diz respeito a entrar no app. Ação nova fica de fora até alguém a pôr aqui.
ACCESS_ACTIONS = frozenset(
    {
        "2fa.code_failed",
        "2fa.disabled",
        "2fa.disabled_by_admin",
        "2fa.enabled",
        "2fa.recovery_codes",
        "2fa.recovery_used",
        "account.created",
        "account.exported",
        "admin.2fa_disabled",
        "admin.backup",
        "admin.granted",
        "admin.invite_created",
        "admin.invite_revoked",
        "admin.job_run",
        "admin.reset_link",
        "admin.revoked",
        "admin.sessions_ended",
        "admin.unlocked",
        "login.blocked",
        "passkey.added",
        "passkey.cloned",
        "passkey.login",
        "passkey.refused",
        "passkey.removed",
        "password.changed",
        "password.reset",
        "password.reset_link",
        "sessions.ended_by_admin",
        "sessions.revoked",
    }
)


class AdminError(DomainError):
    """O pedido não vale para esta conta (mensagem para quem administra)."""


class PersonNotFoundError(DomainError):
    """Nenhuma conta com esse id."""


@dataclass(frozen=True, slots=True)
class Access:
    two_factor: bool
    until: datetime | None  # até quando a tela está liberada nesta sessão; None = trancada


@dataclass(frozen=True, slots=True)
class People:
    """Os repositórios de quem cuida das contas."""

    admin: AdminRepository
    users: UserRepository
    sessions: SessionRepository
    second: TwoFactorRepository
    resets: PasswordResetRepository
    passkeys: PasskeyRepository
    audit: AuditRepository


# --- Linha de comando -------------------------------------------------------------------


def _by_email(people: People, email: str) -> uuid.UUID:
    user = people.users.get_by_email(normalize_email(email))
    if user is None:
        raise AdminError("Nenhuma conta com esse e-mail.")
    return user.id


def grant_admin(people: People, email: str) -> None:
    user_id = _by_email(people, email)
    if not two_factor.is_enabled(people.second, user_id):
        raise AdminError(
            "Ligue antes a verificação em duas etapas dessa conta (tela Conta): sem ela a "
            "Administração não abre."
        )
    people.admin.set_admin(user_id, value=True)
    people.audit.record(user_id, "admin.granted", "Acesso à Administração dado no servidor")


def revoke_admin(people: People, email: str) -> None:
    user_id = _by_email(people, email)
    people.admin.set_admin(user_id, value=False)
    people.admin.lock_all(user_id)
    people.audit.record(user_id, "admin.revoked", "Acesso à Administração retirado no servidor")


# --- Tela -------------------------------------------------------------------------------


def access_of(
    people: People, user_id: uuid.UUID, session_token: str, now: datetime
) -> Access | None:
    """O acesso desta sessão; `None` para quem não administra (a rota responde 404)."""
    if not people.admin.is_admin(user_id):
        return None
    until = people.admin.unlocked_until(user_id, hash_token(session_token))
    return Access(
        two_factor=two_factor.is_enabled(people.second, user_id),
        until=until if until is not None and until > now else None,
    )


def unlock(people: People, user_id: uuid.UUID, session_token: str, now: datetime) -> datetime:
    """Libera a tela nesta sessão. A rota já conferiu a senha e o código."""
    until = now + ADMIN_WINDOW
    people.admin.unlock(user_id, hash_token(session_token), until)
    people.audit.record(user_id, "admin.unlocked", "Administração aberta com senha e código")
    return until


def lock(people: People, user_id: uuid.UUID) -> None:
    people.admin.lock_all(user_id)


def _person(people: People, person_id: uuid.UUID) -> PersonRow:
    person = people.admin.person(person_id)
    if person is None:
        raise PersonNotFoundError("Pessoa não encontrada.")
    return person


def _not_an_admin(people: People, person_id: uuid.UUID) -> PersonRow:
    person = _person(people, person_id)
    if person.is_admin:
        raise AdminError(
            "Para a conta de quem administra, use o comando no servidor: assim uma sessão "
            "roubada não toma o controle do app."
        )
    return person


def reset_link(people: People, admin_id: uuid.UUID, person_id: uuid.UUID, now: datetime) -> str:
    """Token do link de redefinição de senha (aparece só aqui; o banco guarda o hash)."""
    person = _not_an_admin(people, person_id)
    _, token = passwords.create_reset_token(
        people.users, people.resets, email=person.email, now=now
    )
    people.audit.record(
        person_id, "password.reset_link", "Link de redefinição de senha gerado pelo administrador"
    )
    people.audit.record(admin_id, "admin.reset_link", "Link de senha gerado para outra conta")
    return token


def disable_two_factor(people: People, admin_id: uuid.UUID, person_id: uuid.UUID) -> None:
    _not_an_admin(people, person_id)
    remove_second_step(people, person_id)
    people.audit.record(admin_id, "admin.2fa_disabled", "Verificação de outra conta desligada")


def remove_second_step(people: People, person_id: uuid.UUID) -> None:
    """Desliga a segunda etapa e encerra tudo o que estava aberto (sessões e desafios)."""
    people.second.lock_user(person_id)
    if people.second.get(person_id) is None:
        raise AdminError("Essa conta não tem a verificação em duas etapas.")
    people.second.remove(person_id)
    people.second.remove_challenges_for(person_id)
    people.sessions.remove_all(person_id)
    people.audit.record(
        person_id,
        "2fa.disabled_by_admin",
        "Verificação em duas etapas desligada pelo administrador",
    )


def end_sessions(people: People, admin_id: uuid.UUID, person_id: uuid.UUID) -> int:
    """Desconecta todos os aparelhos da pessoa. Devolve quantos."""
    _not_an_admin(people, person_id)
    ended = people.sessions.remove_all(person_id)
    detail = plural.count(ended, "aparelho desconectado", "aparelhos desconectados")
    people.audit.record(person_id, "sessions.ended_by_admin", f"{detail} pelo administrador")
    people.audit.record(admin_id, "admin.sessions_ended", "Aparelhos de outra conta desconectados")
    return ended


def recent_access(people: People) -> Sequence[tuple[str, str, datetime]]:
    """(e-mail, ação, quando) das últimas ações de acesso, sem o detalhe."""
    return people.admin.recent_events(sorted(ACCESS_ACTIONS), AUDIT_LIMIT)
