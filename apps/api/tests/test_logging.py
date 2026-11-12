import pytest

from carteira.core.logging import redact


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("cpf 123.456.789-09 ok", "cpf ***CPF*** ok"),
        ("cpf 12345678909", "cpf ***CPF***"),
        ("cnpj 11.222.333/0001-81", "cnpj ***CNPJ***"),
        ("cartao 4111111111111111", "cartao ***NUM***"),
        ("valor 1234.56", "valor 1234.56"),
    ],
)
def test_redact_masks_pii(raw: str, expected: str) -> None:
    assert redact(raw) == expected
