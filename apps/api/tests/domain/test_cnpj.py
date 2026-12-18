"""CNPJ do cadastro do ativo: dígitos verificadores, também no formato alfanumérico."""

import pytest

from carteira.domain.portfolio.cnpj import clean_cnpj
from carteira.domain.portfolio.profile import InvalidProfileError

# Exemplo clássico (sintético) e o exemplo alfanumérico da Receita (IN RFB 2.229/2024).
NUMERIC = "11222333000181"
ALPHANUMERIC = "12ABC34501DE35"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (NUMERIC, NUMERIC),
        ("11.222.333/0001-81", NUMERIC),
        ("  11 222 333 0001 81 ", NUMERIC),
        ("12.ABC.345/01DE-35", ALPHANUMERIC),
        ("12.abc.345/01de-35", ALPHANUMERIC),
    ],
)
def test_clean_cnpj_keeps_only_the_fourteen_positions(raw: str, expected: str) -> None:
    assert clean_cnpj(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   ", "./-"])
def test_empty_cnpj_is_none(raw: str | None) -> None:
    assert clean_cnpj(raw) is None


@pytest.mark.parametrize(
    "raw",
    [
        "11222333000182",  # segundo dígito errado
        "11222333000191",  # primeiro dígito errado
        "1122233300018",  # 13 posições
        "123.456.789-09",  # CPF
        "00000000000000",  # repetido passa na conta, mas não existe
        "12ABC34501DE3A",  # dígito verificador é sempre número
        "11222333000181\u200b",
    ],
)
def test_invalid_cnpj_is_refused(raw: str) -> None:
    with pytest.raises(InvalidProfileError, match="CNPJ"):
        clean_cnpj(raw)
