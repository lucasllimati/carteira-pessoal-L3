"""Nome curto da corretora: o do arquivo da B3 e o digitado."""

import pytest

from carteira.domain.brokers import broker_in_file, typed_broker


@pytest.mark.parametrize(
    ("label", "name"),
    [
        ("XP INVESTIMENTOS CCTVM S/A", "XP"),
        ("RICO INVESTIMENTOS - GRUPO XP", "Rico"),
        ("CLEAR CORRETORA - GRUPO XP", "Clear"),
        ("BTG PACTUAL CTVM S.A.", "BTG Pactual"),
        ("INTER DISTRIBUIDORA DE TITULOS E VALORES MOBILIARIOS LTDA", "Inter"),
        ("NU INVEST CORRETORA DE VALORES S.A.", "NuInvest"),
        ("ITAÚ CORRETORA DE VALORES S/A", "Itaú"),
        ("INTERACTIVE BROKERS LLC", "Interactive Brokers"),  # não é o Inter
        ("CORRETORA EXEMPLO S.A.", "CORRETORA EXEMPLO S.A."),
        ("", None),
    ],
)
def test_the_long_name_of_the_file_becomes_the_known_one(label: str, name: str | None) -> None:
    assert broker_in_file(label) == name


@pytest.mark.parametrize(
    ("typed", "name"),
    [
        ("xp", "XP"),
        ("btg", "BTG Pactual"),
        ("btg pactual", "BTG Pactual"),
        ("itau", "Itaú"),
        ("XP conjunta", "XP conjunta"),  # a pessoa separa as contas dela
        ("Corretora da Ana", "Corretora da Ana"),
        ("", ""),
    ],
)
def test_what_the_person_types_only_changes_when_it_is_a_known_name(typed: str, name: str) -> None:
    assert typed_broker(typed) == name
