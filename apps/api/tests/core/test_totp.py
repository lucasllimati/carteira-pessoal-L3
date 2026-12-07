"""TOTP (RFC 6238): janela de um passo e proteção contra reuso do mesmo código."""

import pytest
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


# Relógio controlado: instantes fixos nas bordas do passo de 30 s, nunca o relógio real.
STEP = 60_000_000  # passo qualquer; o instante dele é STEP * 30
FIRST_SECOND = STEP * TIME_STEP_SECONDS
LAST_SECOND = FIRST_SECOND + TIME_STEP_SECONDS - 1


@pytest.mark.parametrize(
    ("generated_at", "checked_at", "accepted_step"),
    [
        # Gerado no último segundo do passo e conferido 1 s depois, já no seguinte.
        (LAST_SECOND, LAST_SECOND + 1, STEP),
        # Gerado no primeiro segundo e conferido no último do passo seguinte (59 s).
        (FIRST_SECOND, LAST_SECOND + TIME_STEP_SECONDS, STEP),
        # Relógio do celular 1 s adiantado, já no passo seguinte ao do servidor.
        (LAST_SECOND + 1, LAST_SECOND, STEP + 1),
        # Adiantado até o fim do passo vizinho.
        (LAST_SECOND + TIME_STEP_SECONDS, FIRST_SECOND, STEP + 1),
    ],
)
def test_codes_one_step_away_are_accepted_at_the_edges(
    generated_at: int, checked_at: int, accepted_step: int
) -> None:
    secret = new_secret()

    assert (
        verify_code(secret, code_at(secret, generated_at), checked_at, last_step=None)
        == accepted_step
    )


@pytest.mark.parametrize(
    ("generated_at", "checked_at"),
    [
        # Gerado no último segundo de um passo e conferido no primeiro de dois depois (31 s).
        (LAST_SECOND, LAST_SECOND + 1 + TIME_STEP_SECONDS),
        # Relógio do celular dois passos adiantado, por um segundo.
        (LAST_SECOND + 1 + TIME_STEP_SECONDS, LAST_SECOND),
    ],
)
def test_codes_two_steps_away_are_refused_even_by_one_second(
    generated_at: int, checked_at: int
) -> None:
    secret = new_secret()

    assert verify_code(secret, code_at(secret, generated_at), checked_at, last_step=None) is None


def test_the_same_code_is_refused_after_the_step_turns() -> None:
    """Usado no último segundo do passo, o código ainda está na janela no passo seguinte,
    mas não entra de novo."""
    secret = new_secret()
    typed = code_at(secret, LAST_SECOND)
    used = verify_code(secret, typed, LAST_SECOND, last_step=None)

    assert used == STEP
    assert verify_code(secret, typed, LAST_SECOND + 1, last_step=used) is None
    assert verify_code(
        secret, code_at(secret, LAST_SECOND + 1), LAST_SECOND + 1, last_step=used
    ) == (STEP + 1)


def test_a_newer_step_already_used_blocks_an_older_code_still_in_the_window() -> None:
    """Com o código do passo seguinte já usado, o do passo atual (ainda na janela) não
    volta a valer: só passos depois do último usado."""
    secret = new_secret()

    assert (
        verify_code(secret, code_at(secret, FIRST_SECOND), FIRST_SECOND, last_step=STEP + 1) is None
    )
