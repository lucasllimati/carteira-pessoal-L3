"""Senhas (Argon2id) e tokens de sessão.

- Senha: Argon2id com os parâmetros padrão do argon2-cffi (RFC 9106, perfil de baixa
  memória); nunca guardada nem logada em claro.
- Política: mínimo de MIN_PASSWORD_LENGTH caracteres e recusa de senhas óbvias
  (palavra comum + números, só dígitos, um caractere repetido).
- Sessão: token aleatório de 256 bits entregue ao navegador em cookie HttpOnly; no
  banco fica só o SHA-256 dele, então um vazamento da tabela não dá acesso.
"""

import hashlib
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from carteira.domain.errors import DomainError

MIN_PASSWORD_LENGTH = 12
MIN_DISTINCT_CHARACTERS = 3
_COMMON_WORDS = frozenset(
    {"senha", "password", "qwerty", "admin", "carteira", "abc", "teste", "brasil", "123456"}
)
_hasher = PasswordHasher()


class WeakPasswordError(DomainError):
    """Senha não atende à política mínima."""


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise WeakPasswordError(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.")
    lowered = password.lower()
    letters_only = re.sub(r"[\d\W_]+", "", lowered)
    if (
        lowered.isdigit()
        or len(set(lowered)) < MIN_DISTINCT_CHARACTERS
        or letters_only in _COMMON_WORDS
        or lowered in _COMMON_WORDS
    ):
        raise WeakPasswordError("Senha fácil de adivinhar. Use uma frase com várias palavras.")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
