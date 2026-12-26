"""Pesos, metas e plano de aporte com classes criadas pela pessoa (sem banco)."""

import uuid
from decimal import Decimal

import pytest

from carteira.application.allocation import (
    ClassValue,
    TickerSplit,
    class_breakdown,
    class_label,
    contribution_plan,
    resolve_keys,
)
from carteira.application.asset_settings import AssetSettings, ticker_targets
from carteira.application.custom_classes import checked_name
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.custom_classes import CustomClass, PersonClasses

USD = Currency.USD
ETFS = AssetClass.ETFS_EXTERIOR
BONDS = CustomClass(uuid.UUID(int=1), "Renda fixa EUA", USD, ETFS)
PERSON = PersonClasses(
    overrides={"SGOV": "etfs_exterior"}, custom={BONDS.id: BONDS}, assigned={"SGOV": BONDS.id}
)


def value(key: AssetClass | CustomClass, amount: str) -> ClassValue:
    return ClassValue(USD, key, Money(Decimal(amount), USD), Money(Decimal(amount), USD))


def test_the_custom_class_replaces_the_base_only_in_its_assets() -> None:
    keys = resolve_keys([("SGOV", USD), ("VOO", USD)], PERSON)

    assert keys == {"SGOV": BONDS, "VOO": ETFS}
    assert class_label(keys["SGOV"]) == "Renda fixa EUA"
    assert class_label(keys["VOO"]) == "ETFs exterior"


def test_weights_and_targets_are_separate_from_the_base() -> None:
    slices = class_breakdown(
        [],
        {},
        {USD: {ETFS: Decimal(60), BONDS: Decimal(40)}},
        [value(ETFS, "750"), value(BONDS, "250")],
    )

    assert [(s.asset_class, s.weight_pct, s.target_pct) for s in slices] == [
        (ETFS, Decimal(75), Decimal(60)),
        (BONDS, Decimal(25), Decimal(40)),
    ]
    assert slices[1].target_gap == Money(Decimal(150), USD)


def test_the_contribution_goes_to_the_custom_class_that_is_below() -> None:
    items = contribution_plan(
        [],
        {},
        {ETFS: Decimal(50), BONDS: Decimal(50)},
        Money(Decimal(100), USD),
        [value(ETFS, "200"), value(BONDS, "100")],
        TickerSplit(targets={BONDS: {"SGOV": Decimal(100)}}, ceilings={}, quotes={}),
    )

    assert {item.asset_class: item.amount.amount for item in items} == {
        ETFS: Decimal(0),
        BONDS: Decimal(100),
    }
    assert [t.ticker for t in items[1].tickers] == ["SGOV"]


def test_a_ticker_target_stops_counting_when_the_asset_leaves_the_custom_class() -> None:
    settings = [AssetSettings("SGOV", USD, None, BONDS, Decimal(100))]

    assert ticker_targets(settings, PERSON) == {(USD, BONDS): {"SGOV": Decimal(100)}}
    moved = PersonClasses(overrides=PERSON.overrides, custom=PERSON.custom)
    assert ticker_targets(settings, moved) == {}


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        "ETFs exterior",
        "etfs EXTERIOR",
        "renda fixa eua",
        "Conta 12345-6",
        "123_456_789_01",
    ],
)
def test_bad_or_repeated_names_are_refused(name: str) -> None:
    with pytest.raises(InvalidTransactionError):
        checked_name(name, USD, [BONDS])


def test_the_same_name_may_exist_in_the_other_currency() -> None:
    assert checked_name("  Renda  fixa EUA ", Currency.BRL, [BONDS]) == "Renda fixa EUA"
