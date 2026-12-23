"""Senhas (Argon2id) e tokens de sessão.

- Senha: Argon2id com os parâmetros padrão do argon2-cffi (RFC 9106, perfil de baixa
  memória); nunca guardada nem logada em claro.
- Política: mínimo de MIN_PASSWORD_LENGTH caracteres e recusa de senhas óbvias
  (palavra comum + números, só dígitos, um caractere repetido). "Comum" = as 10 mil senhas
  mais usadas (`common_passwords.txt`, offline, nada sai do computador) e algumas em
  português; vale com dígitos, símbolos e espaços soltos no meio ("Dragon-2026-2026"), com
  acentos e letras de largura total (Unicode NFKD) e com a troca de letras por número ou
  símbolo ("P@ssw0rd2026"). Não pega duas palavras comuns coladas nem sequência de teclado.
- Sessão: token aleatório de 256 bits entregue ao navegador em cookie HttpOnly; no
  banco fica só o SHA-256 dele, então um vazamento da tabela não dá acesso.
"""

import hashlib
import re
import secrets
import unicodedata
from functools import cache
from pathlib import Path
from threading import BoundedSemaphore

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from carteira.domain.errors import DomainError

MIN_PASSWORD_LENGTH = 12
# O mesmo teto dos modelos da API (256): quem chamar fora delas também fica protegido.
MAX_PASSWORD_LENGTH = 256
# Caracteres diferentes, contando símbolos e espaços: "a1!!!!!!!!!!" não vale como 12.
MIN_DISTINCT_CHARACTERS = 5
# Letras trocadas por número ou símbolo ("p@ssw0rd"); o "1" pode ser i ou l, então há duas leituras.
_LEET = {"0": "o", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "!": "i"}
_LEET_TABLES = tuple(str.maketrans({**_LEET, "1": one}) for one in ("i", "l"))
_EDGE_LEET = 2
_LEADING_NON_LETTERS = re.compile(r"\A[\d\W_]*")
_TRAILING_NON_LETTERS = re.compile(r"[\d\W_]*\Z")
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


def _readings(password: str) -> set[str]:
    """O texto como se compara com a lista: sem acento nem largura total, em minúsculas, e
    com as letras trocadas por número ou símbolo lidas de volta. Como o enfeite no fim
    ("2026!") também seria lido como letras ("2o26i"), a troca é feita de novo sobre o texto
    sem o enfeite das pontas, deixando até _EDGE_LEET caracteres que podem ser letra trocada
    ("l0v3 2026", "@dmin"). Só para comparar; o hash é do texto original."""
    decomposed = unicodedata.normalize("NFKD", password)
    plain = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    lead_end = len(plain) - len(_LEADING_NON_LETTERS.sub("", plain, count=1))
    trail_start = len(_TRAILING_NON_LETTERS.sub("", plain, count=1))
    starts = {max(lead_end - extra, 0) for extra in range(_EDGE_LEET + 1)}
    ends = {min(trail_start + extra, len(plain)) for extra in range(_EDGE_LEET + 1)}
    slices = {plain} | {plain[a:b] for a in starts for b in ends if a < b}
    return {
        reading
        for text in slices
        for reading in (text, *(text.translate(table) for table in _LEET_TABLES))
    }


def _is_common(reading: str, common: frozenset[str]) -> bool:
    letters_only = re.sub(r"[\d\W_]+", "", reading)
    compact = re.sub(r"[\W_]+", "", reading)
    repeated = re.fullmatch(r"(.+?)\1+", letters_only)  # "Password!Password!"
    return (
        letters_only in common
        or compact in common
        or reading in common
        or (repeated is not None and repeated.group(1) in common)
    )


def validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise WeakPasswordError(f"A senha precisa ter pelo menos {MIN_PASSWORD_LENGTH} caracteres.")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise WeakPasswordError(f"A senha pode ter no máximo {MAX_PASSWORD_LENGTH} caracteres.")
    lowered = password.lower()
    compact = re.sub(r"[\W_]+", "", lowered)
    common = _common_passwords()
    if (
        lowered.isdigit()
        or compact.isdigit()  # "1234-5678-9012": só números com separador
        or len(set(lowered)) < MIN_DISTINCT_CHARACTERS
        or any(_is_common(reading, common) for reading in _readings(password))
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


# Falta de arquivo ou arquivo quebrado derruba o app na partida, não no primeiro cadastro.
_common_passwords()
