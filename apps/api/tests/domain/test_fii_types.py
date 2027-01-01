"""Tipo e segmento dos FIIs conhecidos (lista fixa, revisável)."""

from carteira.domain.portfolio.fii_types import KNOWN_FIIS, FiiType, fii_type, standard_label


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
    types.add("Papel FI-Infra")

    assert all(item.sector in types for item in KNOWN_FIIS.values())
    assert all(len(code) == 4 and code.isalpha() for code in KNOWN_FIIS)


def test_infrastructure_funds_and_the_renamed_mall_fund() -> None:
    infra = FiiType("Papel FI-Infra", "Debêntures de infraestrutura")
    assert [fii_type(t) for t in ("CDII11", "IFRA11", "JURO11", "KDIF11")] == [infra] * 4
    assert fii_type("PMLL11") == FiiType("Tijolo", "Shoppings")
    assert fii_type("FATN11") == FiiType("Tijolo", "Lajes corporativas")


def test_another_spelling_becomes_the_one_of_the_list() -> None:
    assert standard_label("Papel FI-Ifra") == "Papel FI-Infra"
    assert standard_label("logistica") == "Logística"
    assert standard_label("Meu setor") == "Meu setor"
    assert standard_label(None) is None
