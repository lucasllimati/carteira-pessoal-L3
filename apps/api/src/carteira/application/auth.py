"""Casos de uso de conta e sessão (senha + cookie de sessão; a segunda etapa do login com
2FA fica em `two_factor.py`)."""

import re
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from carteira.adapters.persistence.repositories import SessionRepository, UserRepository
from carteira.core.security import (
    hash_password,
    hash_token,
    new_session_token,
    validate_password,
    verify_password,
)
from carteira.domain.errors import DomainError

# A sessão acaba com 14 dias sem uso; usando, ela se renova até 90 dias depois do login.
SESSION_TTL = timedelta(days=14)
SESSION_MAX_AGE = timedelta(days=90)
# Anotar o uso a cada pedido seria uma gravação por clique; uma por hora basta.
SESSION_TOUCH_EVERY = timedelta(hours=1)
_EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s]{2,63}")
# Hash fixo para gastar o mesmo tempo quando o e-mail não existe (sem enumeração por tempo).
_DUMMY_HASH = hash_password("dummy-password-for-timing")


class InvalidEmailError(DomainError):
    """E-mail em formato inválido."""


class EmailInUseError(DomainError):
    """Já existe conta com este e-mail."""


class InvalidCredentialsError(DomainError):
    """E-mail ou senha incorretos (mensagem única para não revelar qual)."""


def normalize_email(raw: str) -> str:
    email = raw.strip().lower()
    has_control = any(unicodedata.category(char).startswith("C") for char in email)
    if has_control or not _EMAIL.fullmatch(email):
        raise InvalidEmailError("E-mail inválido.")
    return email


def _start_session(sessions: SessionRepository, user_id: uuid.UUID, now: datetime) -> str:
    token = new_session_token()
    sessions.remove_expired(now)
    sessions.add(user_id, hash_token(token), now + SESSION_TTL)
    return token


def check_registration(raw_email: str, password: str) -> str:
    """Valida e-mail e senha sem tocar no banco. Devolve o e-mail normalizado."""
    email = normalize_email(raw_email)
    validate_password(password)
    return email


def register(
    users: UserRepository, sessions: SessionRepository, raw_email: str, password: str
) -> tuple[str, str]:
    """Cria a conta e já abre uma sessão. Devolve (e-mail normalizado, token)."""
    email = check_registration(raw_email, password)
    if users.get_by_email(email) is not None:
        raise EmailInUseError("Já existe uma conta com este e-mail.")
    user = users.add(email, hash_password(password))
    if user is None:  # outro cadastro com o mesmo e-mail venceu a corrida
        raise EmailInUseError("Já existe uma conta com este e-mail.")
    return email, _start_session(sessions, user.id, datetime.now(UTC))


def start_session(sessions: SessionRepository, user_id: uuid.UUID) -> str:
    return _start_session(sessions, user_id, datetime.now(UTC))


def start_session_at(sessions: SessionRepository, user_id: uuid.UUID, now: datetime) -> str:
    return _start_session(sessions, user_id, now)


def authenticate(users: UserRepository, raw_email: str, password: str) -> tuple[str, uuid.UUID]:
    """Confere e-mail e senha (mesmo tempo quando o e-mail não existe). (e-mail, pessoa)."""
    try:
        email = normalize_email(raw_email)
    except InvalidEmailError:
        verify_password(_DUMMY_HASH, password)
        raise InvalidCredentialsError("E-mail ou senha incorretos.") from None
    user = users.get_by_email(email)
    if user is None:
        verify_password(_DUMMY_HASH, password)
        raise InvalidCredentialsError("E-mail ou senha incorretos.")
    if not verify_password(user.password_hash, password):
        raise InvalidCredentialsError("E-mail ou senha incorretos.")
    return email, user.id


def renewed_until(created_at: datetime, now: datetime) -> datetime:
    """Novo prazo de uma sessão em uso, sem passar do teto contado do login."""
    return min(now + SESSION_TTL, created_at + SESSION_MAX_AGE)


@dataclass(frozen=True, slots=True)
class OpenSession:
    user_id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime

    def needs_touch(self, now: datetime) -> bool:
        return now - self.last_seen_at >= SESSION_TOUCH_EVERY


def open_session(sessions: SessionRepository, token: str, now: datetime) -> OpenSession | None:
    row = sessions.find(hash_token(token), now)
    return None if row is None else OpenSession(row.user_id, row.created_at, row.last_seen_at)


def touch(sessions: SessionRepository, token: str, found: OpenSession, now: datetime) -> None:
    sessions.touch(
        hash_token(token),
        now=now,
        unseen_since=now - SESSION_TOUCH_EVERY,
        expires_at=renewed_until(found.created_at, now),
    )


def logout(sessions: SessionRepository, token: str) -> None:
    sessions.remove(hash_token(token))
