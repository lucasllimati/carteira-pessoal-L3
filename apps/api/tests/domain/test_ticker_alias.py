"""Troca de código (de-para): resolver cadeias e recusar ciclos."""

import pytest

from carteira.domain.ticker_alias import InvalidAliasError, check_alias, resolve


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
