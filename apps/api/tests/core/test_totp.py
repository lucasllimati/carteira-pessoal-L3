"""TOTP (RFC 6238): janela de um passo e proteção contra reuso do mesmo código."""

from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP

from carteira.core.totp import (
    TIME_STEP_SECONDS,
    new_secret,
    provisioning_uri,
    secret_bytes,
    verify_code,
)


def code_at(secret: str, timestamp: int) -> str:
    totp = TOTP(secret_bytes(secret), 6, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - RFC 6238
    return totp.generate(timestamp).decode()


def test_secret_is_base32_with_160_bits() -> None:
    secret = new_secret()

    assert len(secret_bytes(secret)) == 20
    assert secret == secret.upper()


def test_current_and_neighbour_steps_are_accepted_once() -> None:
    secret = new_secret()
    now = 1_800_000_000

    step = verify_code(secret, code_at(secret, now - 30), now, last_step=None)

    assert step == (now - 30) // TIME_STEP_SECONDS
    assert verify_code(secret, code_at(secret, now - 30), now, last_step=step) is None
    assert verify_code(secret, code_at(secret, now), now, last_step=step) == step + 1


def test_old_codes_and_garbage_are_refused() -> None:
    secret = new_secret()
    now = 1_800_000_000

    assert verify_code(secret, code_at(secret, now - 120), now, last_step=None) is None
    assert verify_code(secret, "12345", now, last_step=None) is None
    assert verify_code(secret, "abcdef", now, last_step=None) is None
    assert verify_code(secret, " 123 456 ", now, last_step=None) is None


def test_spaces_in_the_typed_code_are_ignored() -> None:
    secret = new_secret()
    now = 1_800_000_000
    code = code_at(secret, now)

    assert verify_code(secret, f"{code[:3]} {code[3:]}", now, last_step=None) is not None


def test_provisioning_uri_names_the_app_without_the_email() -> None:
    uri = provisioning_uri("JBSWY3DPEHPK3PXP", label="ana")

    assert uri.startswith("otpauth://totp/Carteira:ana?")
    assert "secret=JBSWY3DPEHPK3PXP" in uri
    assert "issuer=Carteira" in uri
