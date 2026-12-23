"""Senhas (Argon2id) e tokens de sessão.

- Senha: Argon2id com os parâmetros padrão do argon2-cffi (RFC 9106, perfil de baixa
  memória); nunca guardada nem logada em claro.
- Política: mínimo de MIN_PASSWORD_LENGTH caracteres e recusa de senhas óbvias
  (palavra comum + números, só dígitos, um caractere repetido). "Comum" = as 10 mil senhas
  mais usadas (`common_passwords.txt`, offline, nada sai do computador) e algumas em
  português; vale com dígitos, símbolos e espaços soltos no meio ("Dragon-2026-2026").
- Sessão: token aleatório de 256 bits entregue ao navegador em cookie HttpOnly; no
  banco fica só o SHA-256 dele, então um vazamento da tabela não dá acesso.
"""

import hashlib
import re
import secrets
from functools import cache
from pathlib import Path
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from carteira.domain.errors import DomainError

MIN_PASSWORD_LENGTH = 12
MIN_DISTINCT_CHARACTERS = 3
_COMMON_WORDS = frozenset(
    {
        "senha",
        "password",
        "qwerty",
        "admin",
        "carteira",
        "abc",
        "teste",
        "brasil",
        "123456",
        # Português (a lista pública é quase toda em inglês).
        "minhasenha",
        "mudar",
        "senhaforte",
        "bemvindo",
        "amorzinho",
        "flamengo",
        "corinthians",
        "palmeiras",
        "saopaulo",
        "cruzeiro",
        "gremio",
        "vasco",
        "familia",
        "princesa",
        "deusefiel",
        "benfica",
    }
)
_COMMON_FILE = Path(__file__).with_name("common_passwords.txt")
_hasher = PasswordHasher()
# Cada hash Argon2 usa ~64 MiB: limitar os simultâneos evita derrubar a API por memória.
MAX_CONCURRENT_HASHES = 4
HASH_WAIT_SECONDS = 2.0
_hash_slots = BoundedSemaphore(MAX_CONCURRENT_HASHES)


class WeakPasswordError(DomainError):
    """Senha não atende à política mínima."""


class HashingBusyError(Exception):
    """Todas as vagas de hash ocupadas: responder "tente de novo" em vez de enfileirar."""


@cache
def _common_passwords() -> frozenset[str]:
    """As senhas comuns, já sem símbolos nem espaços (como `validate_password` as compara)."""
    lines = _COMMON_FILE.read_text(encoding="utf-8").splitlines()
    return _COMMON_WORDS | {line for line in lines if line and not line.startswith("#")}


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise WeakPasswordError(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.")
    lowered = password.lower()
    letters_only = re.sub(r"[\d\W_]+", "", lowered)
    compact = re.sub(r"[\W_]+", "", lowered)
    common = _common_passwords()
    if (
        lowered.isdigit()
        or len(set(lowered)) < MIN_DISTINCT_CHARACTERS
        or letters_only in common
        or compact in common
        or lowered in common
    ):
        raise WeakPasswordError("Senha fácil de adivinhar. Use uma frase com várias palavras.")


def _acquire_slot() -> None:
    if not _hash_slots.acquire(timeout=HASH_WAIT_SECONDS):
        raise HashingBusyError


def hash_password(password: str) -> str:
    _acquire_slot()
    try:
        return _hasher.hash(password)
    finally:
        _hash_slots.release()


def verify_password(password_hash: str, password: str) -> bool:
    _acquire_slot()
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False
    finally:
        _hash_slots.release()


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
