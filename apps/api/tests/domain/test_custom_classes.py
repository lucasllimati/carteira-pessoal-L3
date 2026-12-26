"""Classe criada pela pessoa: a base manda no imposto; pesos e metas usam a criada."""

import uuid

import pytest

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.custom_classes import (
    ClassNotFoundError,
    CustomClass,
    PersonClasses,
    base_of,
    class_order,
)

BONDS = CustomClass(uuid.UUID(int=1), "Renda fixa EUA", Currency.USD, AssetClass.ETFS_EXTERIOR)
GOLD = CustomClass(uuid.UUID(int=2), "Ouro", Currency.BRL, AssetClass.ETFS)
PERSON = PersonClasses(
    custom={BONDS.id: BONDS, GOLD.id: GOLD},
    assigned={"SGOV": BONDS.id, "GOLD11": GOLD.id, "ODD": uuid.UUID(int=9)},
)


def test_the_value_of_a_custom_class_is_its_base() -> None:
    assert BONDS.value == "etfs_exterior"
    assert base_of(BONDS) is AssetClass.ETFS_EXTERIOR
    assert base_of(AssetClass.ACOES) is AssetClass.ACOES


def test_the_custom_class_only_counts_in_its_own_currency() -> None:
    assert PERSON.custom_of("SGOV", Currency.USD) == BONDS
    assert PERSON.custom_of("SGOV", Currency.BRL) is None
    assert PERSON.custom_of("ODD", Currency.BRL) is None
    assert PERSON.custom_of("ITSA4", Currency.BRL) is None


def test_require_checks_owner_currency_and_base() -> None:
    assert PERSON.require(GOLD.id, AssetClass.ETFS, Currency.BRL) == GOLD
    with pytest.raises(ClassNotFoundError):
        PERSON.require(uuid.UUID(int=9), AssetClass.ETFS, Currency.BRL)
    with pytest.raises(InvalidTransactionError, match="outra moeda"):
        PERSON.require(GOLD.id, AssetClass.ETFS, Currency.USD)
    with pytest.raises(InvalidTransactionError, match="classe-base"):
        PERSON.require(GOLD.id, AssetClass.ACOES, Currency.BRL)


def test_custom_classes_come_right_after_their_base() -> None:
    keys = [AssetClass.BDRS, GOLD, AssetClass.ACOES, AssetClass.ETFS]

    ordered = sorted(keys, key=lambda key: class_order(Currency.BRL, key))

    assert ordered == [AssetClass.ACOES, AssetClass.ETFS, GOLD, AssetClass.BDRS]
