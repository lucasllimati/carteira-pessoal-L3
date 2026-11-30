"""Troca de código (de-para): resolver cadeias e recusar ciclos."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.ticker_alias import (
    MAX_GROUP,
    InvalidAliasError,
    check_alias,
    code_groups,
    equivalents,
    resolve,
)


def test_a_code_without_alias_stays() -> None:
    assert resolve({}, "ITSA4") == "ITSA4"


def test_the_old_code_becomes_the_new_one() -> None:
    assert resolve({"TRPL4": "ISAE4"}, "TRPL4") == "ISAE4"


def test_chains_are_followed() -> None:
    assert resolve({"AAAA3": "BBBB3", "BBBB3": "CCCC3"}, "AAAA3") == "CCCC3"


@pytest.mark.parametrize(
    ("aliases", "old", "new"),
    [
        ({}, "ITSA4", "ITSA4"),
        ({"ISAE4": "TRPL4"}, "TRPL4", "ISAE4"),
        ({"BBBB3": "CCCC3", "CCCC3": "AAAA3"}, "AAAA3", "BBBB3"),
    ],
)
def test_same_code_and_cycles_are_refused(aliases: dict[str, str], old: str, new: str) -> None:
    with pytest.raises(InvalidAliasError):
        check_alias(aliases, old, new)


def test_a_new_alias_is_accepted_when_it_does_not_loop() -> None:
    check_alias({"NUBR33": "ROXO34"}, "TRPL4", "ISAE4")


def _chain(size: int) -> dict[str, str]:
    """A01 → A02 → ... → A<size>."""
    return {f"A{i:02d}": f"A{i + 1:02d}" for i in range(1, size)}


def test_a_long_cycle_is_refused() -> None:
    """Ciclo maior que o teto de passos de `resolve` também é recusado."""
    with pytest.raises(InvalidAliasError, match="ciclo"):
        check_alias(_chain(22), "A22", "A01")


def test_a_chain_too_long_is_refused() -> None:
    with pytest.raises(InvalidAliasError, match="longa"):
        check_alias(_chain(25), "A25", "ZZZZ3")


def test_equivalents_are_every_code_that_leads_to_the_same_one() -> None:
    aliases = {"AAAA3": "BBBB3", "BBBB3": "CCCC3", "XXXX3": "CCCC3", "NUBR33": "ROXO34"}

    assert equivalents(aliases, "BBBB3") == {"AAAA3", "BBBB3", "CCCC3", "XXXX3"}
    assert equivalents(aliases, "ITSA4") == {"ITSA4"}


@given(st.dictionaries(st.sampled_from("ABCDEFGH"), st.sampled_from("ABCDEFGH"), max_size=8))
def test_accepted_aliases_never_loop(pairs: dict[str, str]) -> None:
    """Propriedade: aceitando uma a uma só as trocas válidas, toda cadeia termina."""
    accepted: dict[str, str] = {}
    for old, new in pairs.items():
        try:
            check_alias(accepted, old, new)
        except InvalidAliasError:
            continue
        accepted[old] = new
    for code in accepted:
        seen = {code}
        current = code
        while current in accepted:
            current = accepted[current]
            assert current not in seen
            seen.add(current)


def test_too_many_codes_for_one_security_are_refused() -> None:
    """Teto de códigos por papel: muitas trocas para o mesmo código custam caro na
    importação (cada linha confere a chave de cada código) e não acontecem de verdade."""
    aliases = {f"A{i:02d}": "XXXX3" for i in range(1, MAX_GROUP)}

    with pytest.raises(InvalidAliasError, match="códigos"):
        check_alias(aliases, "ZZZZ3", "XXXX3")


def test_groups_index_every_code_of_a_security() -> None:
    aliases = {"AAAA3": "BBBB3", "BBBB3": "CCCC3", "NUBR33": "ROXO34"}

    groups = code_groups(aliases)

    assert groups["AAAA3"] == groups["CCCC3"] == {"AAAA3", "BBBB3", "CCCC3"}
    assert groups["ROXO34"] == {"NUBR33", "ROXO34"}
    assert "ITSA4" not in groups
