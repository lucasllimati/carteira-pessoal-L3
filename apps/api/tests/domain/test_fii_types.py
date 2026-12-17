"""Tipo e segmento dos FIIs conhecidos (lista fixa, revisável)."""

from carteira.domain.portfolio.fii_types import KNOWN_FIIS, FiiType, fii_type


def test_a_known_fii_gets_its_type_and_segment() -> None:
    assert fii_type("HGLG11") == FiiType("Tijolo", "Logística")
    assert fii_type("MXRF11") == FiiType("Papel", "Recebíveis (CRI)")
    assert fii_type("KNRI11") == FiiType("Tijolo", "Híbrido")


def test_the_lookup_uses_the_four_letter_code() -> None:
    assert fii_type("hglg11") == FiiType("Tijolo", "Logística")
    assert fii_type("HGLG12") == FiiType("Tijolo", "Logística")


def test_an_unknown_fii_has_no_suggestion() -> None:
    assert fii_type("ZZZZ11") is None


def test_every_entry_uses_the_fixed_types() -> None:
    types = {"Tijolo", "Papel", "Híbrido", "Fundo de fundos", "Desenvolvimento", "Fiagro"}

    assert all(item.sector in types for item in KNOWN_FIIS.values())
    assert all(len(code) == 4 and code.isalpha() for code in KNOWN_FIIS)
