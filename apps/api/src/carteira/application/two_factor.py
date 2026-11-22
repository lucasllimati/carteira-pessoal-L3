"""Verificação em duas etapas (TOTP) e a segunda etapa do login.

- **Cadastro:** pede a senha de novo, gera um segredo novo (cifrado com a chave da
  pessoa) e devolve o QR e o segredo para o aplicativo autenticador. Só liga depois de
  um código certo; aí nascem 10 códigos de recuperação (aparecem uma vez).
- **Login:** com o 2FA ligado, a senha certa não abre sessão: abre um desafio de 5
  minutos (cookie HttpOnly) com até 5 tentativas, reservadas de forma atômica antes de
  conferir o código (pedidos em paralelo não furam). O código (ou um de recuperação)
  troca o desafio por uma sessão. Um código já usado não entra de novo.
- **Limite por pessoa:** cada login abre um desafio novo, então os códigos errados também
  contam por pessoa, somando todos os desafios: até `MAX_FAILED_CODES_PER_HOUR` por hora e
  `MAX_FAILED_CODES_PER_DAY` por dia. A contagem é a própria auditoria (`2fa.code_failed`),
  no banco: sobrevive a reinício e a vários processos, e a pessoa vê na atividade que
  alguém acertou a senha dela.
- **Desligar, gerar novos códigos, encerrar outras sessões ou apagar a conta:** senha e
  um código válido (`confirm_if_enabled`).
- **Códigos de recuperação:** só o HMAC com uma chave derivada da mestra (`keyed_hash`);
  um dump do banco não permite testá-los por força bruta.
"""

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

import segno

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.application.account import verify_current_password
from carteira.application.auth import SESSION_TTL
from carteira.core.crypto import FieldCipher, keyed_hash, new_wrapped_data_key
from carteira.core.security import hash_token, new_session_token
from carteira.core.totp import new_secret, provisioning_uri, verify_code
from carteira.domain.errors import DomainError

CHALLENGE_TTL = timedelta(minutes=5)
MAX_CHALLENGE_ATTEMPTS = 5
MAX_FAILED_CODES_PER_HOUR = 10
MAX_FAILED_CODES_PER_DAY = 30
FAILED_CODE_ACTION = "2fa.code_failed"
RECOVERY_CODES = 10
# Sem 0/O e 1/I: o código é lido de um papel e digitado.
_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_RECOVERY_HALF = 5


class TwoFactorError(DomainError):
    """Base dos erros de verificação em duas etapas."""


class InvalidCodeError(TwoFactorError):
    """Código errado, vencido ou já usado."""


class CodeRequiredError(InvalidCodeError):
    """A ação pede um código porque a verificação em duas etapas está ligada."""


class AlreadyEnabledError(TwoFactorError):
    """A verificação em duas etapas já está ligada."""


class NotEnabledError(TwoFactorError):
    """A verificação em duas etapas não está ligada (ou o cadastro não começou)."""


class ChallengeExpiredError(TwoFactorError):
    """O desafio da segunda etapa venceu ou passou do limite de tentativas."""


class TooManyFailuresError(TwoFactorError):
    """Códigos errados demais para esta pessoa (somando os desafios) na última janela."""


@dataclass(frozen=True, slots=True)
class Setup:
    secret: str  # para digitar no aplicativo, se o QR não funcionar
    qr_data_uri: str  # SVG em data URI (imagem; sem script)


@dataclass(frozen=True, slots=True)
class Status:
    enabled: bool
    recovery_codes_left: int


@dataclass(frozen=True, slots=True)
class _StoredSecret:
    value: str
    sealed: bytes
    last_step: int | None


def _context(user_id: uuid.UUID) -> str:
    return f"user_totp.secret:{user_id}"


def _cipher(users: UserRepository, user_id: uuid.UUID, master_key: str) -> FieldCipher:
    owner = str(user_id)
    wrapped = users.ensure_data_key(user_id, new_wrapped_data_key(master_key, owner=owner))
    return FieldCipher.for_user(master_key, wrapped, owner=owner)


def _recovery_hash(code: str, master_key: str) -> str:
    normalized = code.upper().replace("-", "").replace(" ", "")
    return keyed_hash(master_key, normalized, purpose="recovery-code")


def _new_recovery_code() -> str:
    chars = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(2 * _RECOVERY_HALF))
    return f"{chars[:_RECOVERY_HALF]}-{chars[_RECOVERY_HALF:]}"


def status(repo: TwoFactorRepository, user_id: uuid.UUID) -> Status:
    row = repo.get(user_id)
    enabled = row is not None and row.enabled_at is not None
    return Status(enabled, repo.unused_recovery_codes(user_id) if enabled else 0)


def is_enabled(repo: TwoFactorRepository, user_id: uuid.UUID) -> bool:
    row = repo.get(user_id)
    return row is not None and row.enabled_at is not None


def start_setup(
    users: UserRepository,
    repo: TwoFactorRepository,
    user_id: uuid.UUID,
    *,
    password: str,
    master_key: str,
    label: str,
) -> Setup:
    verify_current_password(users, user_id, password)
    if is_enabled(repo, user_id):
        raise AlreadyEnabledError("A verificação em duas etapas já está ligada.")
    secret = new_secret()
    cipher = _cipher(users, user_id, master_key)
    repo.save_pending(user_id, cipher.encrypt(secret, context=_context(user_id)))
    uri = provisioning_uri(secret, label=label)
    qr = segno.make(uri, error="m").svg_data_uri(scale=5, border=2)
    return Setup(secret=secret, qr_data_uri=qr)


def _secret(
    users: UserRepository, repo: TwoFactorRepository, user_id: uuid.UUID, master_key: str
) -> _StoredSecret:
    row = repo.get(user_id)
    if row is None:
        raise NotEnabledError("Comece o cadastro da verificação em duas etapas.")
    value = _cipher(users, user_id, master_key).decrypt(row.secret, context=_context(user_id))
    return _StoredSecret(value, row.secret, row.last_step)


def enable(
    users: UserRepository,
    repo: TwoFactorRepository,
    user_id: uuid.UUID,
    *,
    code: str,
    master_key: str,
    now: datetime,
) -> list[str]:
    """Liga com o primeiro código certo; devolve os códigos de recuperação (uma vez)."""
    if is_enabled(repo, user_id):
        raise AlreadyEnabledError("A verificação em duas etapas já está ligada.")
    stored = _secret(users, repo, user_id, master_key)
    step = verify_code(stored.value, code, int(now.timestamp()), last_step=None)
    if step is None:
        raise InvalidCodeError("Código incorreto. Confira o horário do celular e tente de novo.")
    # Atômico: liga só o segredo conferido e só se ainda estiver pendente. Dois pedidos em
    # paralelo, ou um cadastro novo noutra aba, não geram dois conjuntos de códigos nem
    # ligam um segredo que o celular não tem.
    if not repo.enable(user_id, now, step, secret=stored.sealed):
        raise AlreadyEnabledError("A verificação em duas etapas mudou em outra tela. Recarregue.")
    return _new_recovery_codes(repo, user_id, master_key)


def _new_recovery_codes(
    repo: TwoFactorRepository, user_id: uuid.UUID, master_key: str
) -> list[str]:
    codes = [_new_recovery_code() for _ in range(RECOVERY_CODES)]
    repo.replace_recovery_codes(user_id, [_recovery_hash(c, master_key) for c in codes])
    return codes


def check_code(
    users: UserRepository,
    repo: TwoFactorRepository,
    user_id: uuid.UUID,
    *,
    code: str,
    master_key: str,
    now: datetime,
) -> str:
    """Confere um código do aplicativo ou de recuperação; devolve qual foi usado.

    O passo do aplicativo e o código de recuperação são gravados como usados na hora.
    """
    if not is_enabled(repo, user_id):
        raise NotEnabledError("A verificação em duas etapas não está ligada.")
    stored = _secret(users, repo, user_id, master_key)
    step = verify_code(stored.value, code, int(now.timestamp()), last_step=stored.last_step)
    if step is not None and repo.use_step(user_id, step):
        return "app"
    if repo.use_recovery_code(user_id, _recovery_hash(code, master_key), now):
        return "recovery"
    raise InvalidCodeError("Código incorreto ou já usado.")


def confirm_if_enabled(
    users: UserRepository,
    repo: TwoFactorRepository,
    user_id: uuid.UUID,
    *,
    code: str | None,
    master_key: str,
    now: datetime,
) -> None:
    """Com o 2FA ligado, ações sensíveis (encerrar sessões, apagar a conta) pedem o código:
    uma sessão roubada junto com a senha não basta para apagar tudo."""
    if not is_enabled(repo, user_id):
        return
    if not code or not code.strip():
        raise CodeRequiredError("Digite também o código do aplicativo (ou um de recuperação).")
    check_code(users, repo, user_id, code=code, master_key=master_key, now=now)


def disable(
    users: UserRepository,
    repo: TwoFactorRepository,
    user_id: uuid.UUID,
    *,
    password: str,
    code: str,
    master_key: str,
    now: datetime,
) -> None:
    verify_current_password(users, user_id, password)
    check_code(users, repo, user_id, code=code, master_key=master_key, now=now)
    repo.remove(user_id)


def regenerate_recovery_codes(
    users: UserRepository,
    repo: TwoFactorRepository,
    user_id: uuid.UUID,
    *,
    password: str,
    code: str,
    master_key: str,
    now: datetime,
) -> list[str]:
    verify_current_password(users, user_id, password)
    check_code(users, repo, user_id, code=code, master_key=master_key, now=now)
    return _new_recovery_codes(repo, user_id, master_key)


def start_challenge(repo: TwoFactorRepository, user_id: uuid.UUID, now: datetime) -> str:
    """Desafio da segunda etapa (o token vai num cookie HttpOnly; só o hash fica)."""
    token = new_session_token()
    repo.remove_expired_challenges(now)
    repo.add_challenge(hash_token(token), user_id, now + CHALLENGE_TTL)
    return token


def finish_challenge(
    users: UserRepository,
    repo: TwoFactorRepository,
    sessions: SessionRepository,
    audit: AuditRepository,
    *,
    token: str,
    code: str,
    master_key: str,
    now: datetime,
) -> tuple[uuid.UUID, str, str]:
    """Troca o desafio por uma sessão: (pessoa, token da sessão, tipo de código usado)."""
    token_hash = hash_token(token)
    reserved = repo.reserve_attempt(token_hash, now, MAX_CHALLENGE_ATTEMPTS)
    if reserved is None:
        repo.remove_challenge(token_hash)
        raise ChallengeExpiredError("O tempo para o código acabou. Entre com a senha de novo.")
    user_id, attempts = reserved
    # Um pedido por vez para a mesma pessoa: a contagem de falhas não fura em paralelo.
    repo.lock_user(user_id)
    _check_failure_budget(audit, user_id, now)
    try:
        used = check_code(users, repo, user_id, code=code, master_key=master_key, now=now)
    except InvalidCodeError:
        audit.record(user_id, FAILED_CODE_ACTION, "Senha certa, mas código errado no login")
        if attempts >= MAX_CHALLENGE_ATTEMPTS:
            repo.remove_challenge(token_hash)
            raise ChallengeExpiredError(
                "Muitos códigos errados. Entre com a senha de novo."
            ) from None
        raise
    repo.remove_challenge(token_hash)
    session_token = new_session_token()
    sessions.remove_expired(now)
    sessions.add(user_id, hash_token(session_token), now + SESSION_TTL)
    return user_id, session_token, used


def _check_failure_budget(audit: AuditRepository, user_id: uuid.UUID, now: datetime) -> None:
    last_hour = audit.count_since(user_id, FAILED_CODE_ACTION, now - timedelta(hours=1))
    last_day = audit.count_since(user_id, FAILED_CODE_ACTION, now - timedelta(days=1))
    if last_hour >= MAX_FAILED_CODES_PER_HOUR or last_day >= MAX_FAILED_CODES_PER_DAY:
        raise TooManyFailuresError(
            "Muitos códigos errados nesta conta. Aguarde uma hora e tente de novo."
        )
