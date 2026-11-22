"""TOTP (RFC 6238) para a verificação em duas etapas, com o `cryptography`.

- Segredo de 160 bits em base32 (o formato que os aplicativos autenticadores leem).
- Código de 6 dígitos a cada 30 s, SHA-1 (o padrão de todos os autenticadores).
- Aceita o passo atual e o vizinho de cada lado (relógio do celular um pouco fora).
- Nunca aceita um passo igual ou anterior ao último usado: o mesmo código não entra
  duas vezes (quem o viu por cima do ombro não reaproveita).
"""

import base64
import secrets
from urllib.parse import quote, urlencode

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor import InvalidToken
from cryptography.hazmat.primitives.twofactor.totp import TOTP

TIME_STEP_SECONDS = 30
DIGITS = 6
_SECRET_BYTES = 20
_WINDOW = 1
ISSUER = "Carteira"


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(_SECRET_BYTES)).decode()


def secret_bytes(secret: str) -> bytes:
    return base64.b32decode(secret.upper())


def provisioning_uri(secret: str, *, label: str) -> str:
    """`otpauth://` que o aplicativo autenticador lê pelo QR. O rótulo é só um apelido."""
    query = urlencode(
        {"secret": secret, "issuer": ISSUER, "digits": DIGITS, "period": TIME_STEP_SECONDS}
    )
    return f"otpauth://totp/{quote(ISSUER)}:{quote(label)}?{query}"


def verify_code(secret: str, code: str, now: int, *, last_step: int | None) -> int | None:
    """Passo de tempo aceito (para gravar como o último) ou `None`."""
    typed = code.replace(" ", "")
    if len(typed) != DIGITS or not typed.isdigit():
        return None
    totp = TOTP(secret_bytes(secret), DIGITS, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - SHA-1 é o padrão do RFC 6238 nos autenticadores
    current = now // TIME_STEP_SECONDS
    for step in range(current - _WINDOW, current + _WINDOW + 1):
        if last_step is not None and step <= last_step:
            continue
        try:
            totp.verify(typed.encode(), step * TIME_STEP_SECONDS)
        except InvalidToken:
            continue
        return step
    return None
