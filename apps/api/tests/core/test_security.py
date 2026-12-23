import pytest

from carteira.core.security import (
    MIN_PASSWORD_LENGTH,
    WeakPasswordError,
    _common_passwords,
    hash_password,
    hash_token,
    new_session_token,
    validate_password,
    verify_password,
)


@pytest.mark.usefixtures("real_password_hashing")
def test_password_hash_is_argon2id_and_verifies() -> None:
    """Produção: Argon2id no perfil de baixa memória da RFC 9106 (os demais testes usam um
    hasher barato, ver conftest)."""
    hashed = hash_password("uma senha longa o bastante")

    assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert verify_password(hashed, "uma senha longa o bastante")
    assert not verify_password(hashed, "outra senha qualquer!!")


def test_same_password_gets_different_hashes() -> None:
    assert hash_password("uma senha longa o bastante") != hash_password(
        "uma senha longa o bastante"
    )


def test_verify_rejects_garbage_hash() -> None:
    assert not verify_password("not-a-hash", "qualquer coisa aqui")


@pytest.mark.parametrize("password", ["curta", "x" * (MIN_PASSWORD_LENGTH - 1), "senha123456789"])
def test_weak_passwords_are_rejected(password: str) -> None:
    with pytest.raises(WeakPasswordError):
        validate_password(password)


def test_long_password_is_accepted() -> None:
    validate_password("cavalo bateria grampo correto")


def test_session_tokens_are_random_and_stored_only_as_hash() -> None:
    first, second = new_session_token(), new_session_token()

    assert first != second
    assert len(first) >= 40
    assert hash_token(first) == hash_token(first)
    assert hash_token(first) != first
    assert len(hash_token(first)) == 64


@pytest.mark.parametrize(
    "password",
    [
        "Dragon-2026-2026",  # palavra comum + números e símbolos
        "iloveyou123456",
        "Football!!!!2026",
        "monkey 1234 5678",
        "M-A-S-T-E-R-2026-2026",  # a palavra soletrada com separadores
        "minhasenha1234567",  # pt-BR
        "Flamengo@2026#2026",
    ],
)
def test_common_passwords_with_numbers_and_symbols_are_rejected(password: str) -> None:
    """A lista offline de senhas comuns vale também com dígitos, símbolos e espaços soltos."""
    with pytest.raises(WeakPasswordError):
        validate_password(password)


@pytest.mark.parametrize(
    "password",
    [
        "cavalo bateria grampo correto",
        "o cafe da manha custa 12 reais",
        "Tres-pratos-de-trigo-para-tres",
    ],
)
def test_passphrases_are_not_blocked_by_the_common_list(password: str) -> None:
    validate_password(password)


def test_the_common_password_list_is_loaded_and_normalized() -> None:
    words = _common_passwords()

    assert len(words) > 5_000
    assert {"password", "dragon", "monkey", "senha"} <= words
    assert all(w == w.lower() and w.isalnum() and len(w) >= 3 for w in words)
