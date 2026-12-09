"""Cifra campo a campo: AES-256-GCM com chave por pessoa embrulhada pela chave mestra."""

import base64
import hashlib
import os

import pytest

from carteira.core.crypto import (
    DecryptionError,
    FieldCipher,
    keyed_hash,
    master_key_ready,
    new_wrapped_data_key,
)

MASTER = base64.b64encode(b"m" * 32).decode()
OTHER_MASTER = base64.b64encode(b"o" * 32).decode()
ANA = "0b0e6d2c-0000-4000-8000-00000000000a"
BIA = "0b0e6d2c-0000-4000-8000-00000000000b"


def test_round_trip_with_the_person_key() -> None:
    wrapped = new_wrapped_data_key(MASTER, owner=ANA)
    cipher = FieldCipher.for_user(MASTER, wrapped, owner=ANA)

    sealed = cipher.encrypt("JBSWY3DPEHPK3PXP", context="user_totp.secret:ana")

    assert b"JBSWY3DPEHPK3PXP" not in sealed
    assert cipher.decrypt(sealed, context="user_totp.secret:ana") == "JBSWY3DPEHPK3PXP"


def test_each_encryption_uses_a_fresh_nonce() -> None:
    cipher = FieldCipher.for_user(MASTER, new_wrapped_data_key(MASTER, owner=ANA), owner=ANA)

    assert cipher.encrypt("x", context="c") != cipher.encrypt("x", context="c")


def test_a_value_moved_to_another_column_or_person_does_not_open() -> None:
    cipher = FieldCipher.for_user(MASTER, new_wrapped_data_key(MASTER, owner=ANA), owner=ANA)
    sealed = cipher.encrypt("segredo", context="user_totp.secret:ana")

    with pytest.raises(DecryptionError):
        cipher.decrypt(sealed, context="user_totp.secret:bia")


def test_another_person_key_or_master_key_does_not_open() -> None:
    ana = FieldCipher.for_user(MASTER, new_wrapped_data_key(MASTER, owner=ANA), owner=ANA)
    bia = FieldCipher.for_user(MASTER, new_wrapped_data_key(MASTER, owner=ANA), owner=ANA)
    sealed = ana.encrypt("segredo", context="c")

    with pytest.raises(DecryptionError):
        bia.decrypt(sealed, context="c")
    with pytest.raises(DecryptionError):
        FieldCipher.for_user(OTHER_MASTER, new_wrapped_data_key(MASTER, owner=ANA), owner=ANA)


def test_tampered_or_truncated_values_are_refused() -> None:
    cipher = FieldCipher.for_user(MASTER, new_wrapped_data_key(MASTER, owner=ANA), owner=ANA)
    sealed = bytearray(cipher.encrypt("segredo", context="c"))
    sealed[-1] ^= 1

    with pytest.raises(DecryptionError):
        cipher.decrypt(bytes(sealed), context="c")
    with pytest.raises(DecryptionError):
        cipher.decrypt(os.urandom(5), context="c")


def test_a_wrapped_key_copied_to_another_person_does_not_open() -> None:
    wrapped = new_wrapped_data_key(MASTER, owner=ANA)

    with pytest.raises(DecryptionError):
        FieldCipher.for_user(MASTER, wrapped, owner=BIA)


@pytest.mark.parametrize("bad", ["", "curta", "!!!!" + MASTER[4:], MASTER + "@@"])
def test_a_malformed_master_key_is_a_decryption_error(bad: str) -> None:
    assert master_key_ready(bad) is False
    with pytest.raises(DecryptionError):
        new_wrapped_data_key(bad, owner=ANA)


def test_keyed_hash_depends_on_the_master_key_and_the_purpose() -> None:
    first = keyed_hash(MASTER, "ABCDE12345", purpose="recovery")

    assert first == keyed_hash(MASTER, "ABCDE12345", purpose="recovery")
    assert first != keyed_hash(OTHER_MASTER, "ABCDE12345", purpose="recovery")
    assert first != keyed_hash(MASTER, "ABCDE12345", purpose="outro")
    # Um dump do banco sem a chave mestra não permite testar códigos por força bruta.
    assert first != hashlib.sha256(b"ABCDE12345").hexdigest()
    assert len(first) == 64


def test_bytes_round_trip_keeps_binary_content_and_matches_text_sealing() -> None:
    wrapped = new_wrapped_data_key(MASTER, owner=ANA)
    cipher = FieldCipher.for_user(MASTER, wrapped, owner=ANA)
    content = b"\x89PNG\r\n\x1a\n\xff\x00\xfe"
    context = "finance_attachments.content:ana"

    sealed = cipher.encrypt_bytes(content, context=context)
    text = cipher.encrypt("descrição", context=context)

    assert content not in sealed
    assert cipher.decrypt_bytes(sealed, context=context) == content
    assert cipher.decrypt_bytes(text, context=context) == "descrição".encode()
    with pytest.raises(DecryptionError):
        cipher.decrypt_bytes(sealed, context="finance_attachments.content:bia")
