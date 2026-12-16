"""Nome do ativo ao lado do código: limpeza do nome público do provedor."""

import pytest

from carteira.domain.asset_name import MAX_NAME, display_name


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Itaúsa S.A.", "Itaúsa"),
        ("WEG S.A.", "WEG"),
        ("Petróleo Brasileiro S.A. - Petrobras", "Petrobras"),
        ("Companhia Energética de Minas Gerais - CEMIG", "CEMIG"),
        ("B3 S.A. - Brasil, Bolsa, Balcão", "B3"),
        ("Kinea Renda Imobiliária Fundo de Investimento Imobiliário", "Kinea Renda Imobiliária"),
        ("Patria Renda Urbana - Fundo De Investimento Imobiliario", "Patria Renda Urbana"),
        ("Xp Malls Fundo Investimentos Imobiliarios", "Xp Malls"),
        ("Suno Agro - Fiagro-Imobiliario", "Suno Agro"),
        (
            "ISHARES IBOVESPA CLASSE DE ÍNDICE - RESPONSABILIDADE LIMITADA",
            "iShares Ibovespa",
        ),
        (
            "HASHDEX NASDAQ CME CRYPTO INDEX FUNDO DE ÍNDICE - RESPONSABILIDADE LIMITADA",
            "Hashdex Nasdaq CME Crypto Index",
        ),
        ("Vanguard S&P 500 ETF", "Vanguard S&P 500 ETF"),
        ("Vanguard Total World Stock Index Fund ETF Shares",) * 2,
        ("Apple Inc.", "Apple"),
        ("Exemplo Holdings, Inc.", "Exemplo Holdings"),
        ("Johnson & Johnson", "Johnson & Johnson"),
        ("Exemplo Group - Class B", "Exemplo Group - Class B"),
        ("  Vale   S.A. ", "Vale"),
    ],
)
def test_public_names_become_short_and_readable(raw: str, expected: str) -> None:
    assert display_name(raw) == expected


@pytest.mark.parametrize(
    "raw", [None, 12, "", "   ", " - ", "S\u202eA", "a\x00b", "\ud800", "x" * 301]
)
def test_unusable_names_are_dropped(raw: object) -> None:
    assert display_name(raw) is None


def test_fund_named_only_by_its_type_keeps_the_text_and_long_names_are_cut() -> None:
    assert display_name("Fundo de Investimento Imobiliário Exemplo") is not None
    cut = display_name("palavra " * 20)
    assert cut is not None
    assert len(cut) <= MAX_NAME
    assert cut.endswith("…")
