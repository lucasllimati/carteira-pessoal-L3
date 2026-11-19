"""Plano de aporte por classe: só compra, proporcional ao que falta para a meta."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.errors import CurrencyMismatchError, InvalidTransactionError
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.rebalance import (
    plan_contribution,
    split_by_weights,
    validate_targets,
)

A, F, E = AssetClass.ACOES, AssetClass.FIIS, AssetClass.ETFS


def brl(amount: str | Decimal) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def test_contribution_goes_to_the_class_below_its_target() -> None:
    plan = plan_contribution(
        {A: brl("900"), F: brl("100")}, {A: Decimal(50), F: Decimal(50)}, brl("100")
    )

    assert plan == {A: brl("0.00"), F: brl("100.00")}


def test_contribution_is_split_by_how_much_each_class_misses() -> None:
    # Total depois do aporte: 2.000 → metas 1.000/600/400; faltam 1.000, 300 e 100.
    plan = plan_contribution(
        {A: brl("0"), F: brl("300"), E: brl("300")},
        {A: Decimal(50), F: Decimal(30), E: Decimal(20)},
        brl("1400"),
    )

    assert plan == {A: brl("1000.00"), F: brl("300.00"), E: brl("100.00")}


def test_classes_held_without_target_get_nothing() -> None:
    plan = plan_contribution(
        {A: brl("0"), AssetClass.OUTROS: brl("1000")},
        {A: Decimal(100)},
        brl("50"),
    )

    assert plan == {A: brl("50.00")}


def test_cents_always_add_up_to_the_contribution() -> None:
    plan = plan_contribution(
        {A: brl("0"), F: brl("0"), E: brl("0")},
        {A: Decimal("33.33"), F: Decimal("33.33"), E: Decimal("33.34")},
        brl("100"),
    )

    assert sum((m.amount for m in plan.values()), Decimal(0)) == Decimal("100.00")
    assert all(m.amount.as_tuple().exponent == -2 for m in plan.values())


@pytest.mark.parametrize(
    "targets",
    [
        {A: Decimal(60), F: Decimal(30)},
        {A: Decimal(110), F: Decimal(-10)},
        {},
    ],
)
def test_targets_must_add_up_to_100_without_negatives(targets: dict[AssetClass, Decimal]) -> None:
    with pytest.raises(InvalidTransactionError):
        validate_targets(targets)


@pytest.mark.parametrize("amount", ["0", "-10", "10.001"])
def test_contribution_must_be_positive_cents(amount: str) -> None:
    with pytest.raises(InvalidTransactionError):
        plan_contribution({A: brl("0")}, {A: Decimal(100)}, brl(amount))


def test_currencies_cannot_mix() -> None:
    with pytest.raises(CurrencyMismatchError):
        plan_contribution({A: Money(Decimal(10), Currency.USD)}, {A: Decimal(100)}, brl("10"))


# --- propriedades ---------------------------------------------------------------------

CLASSES = [A, F, E, AssetClass.BDRS]
amounts = st.decimals(min_value=Decimal(0), max_value=Decimal(1_000_000), places=2)
weights = st.lists(st.integers(1, 100), min_size=1, max_size=len(CLASSES))


@given(
    current=st.lists(amounts, min_size=len(CLASSES), max_size=len(CLASSES)),
    raw_weights=weights,
    contribution=st.decimals(min_value=Decimal("0.01"), max_value=Decimal(500_000), places=2),
)
def test_plan_properties(
    current: list[Decimal], raw_weights: list[int], contribution: Decimal
) -> None:
    classes = CLASSES[: len(raw_weights)]
    total_weight = sum(raw_weights)
    # Metas inteiras somando 100: o resto da divisão vai para a primeira classe.
    targets = {
        c: Decimal(w * 100 // total_weight) for c, w in zip(classes, raw_weights, strict=True)
    }
    targets[classes[0]] += Decimal(100) - sum(targets.values())
    holdings = {c: brl(v) for c, v in zip(CLASSES, current, strict=True)}

    plan = plan_contribution(holdings, targets, brl(contribution))

    assert set(plan) == set(targets)
    assert sum((m.amount for m in plan.values()), Decimal(0)) == contribution
    assert all(m.amount >= 0 for m in plan.values())
    total_after = sum(current, Decimal(0)) + contribution
    for asset_class, money in plan.items():
        ideal = total_after * targets[asset_class] / 100
        if holdings[asset_class].amount >= ideal:
            assert money.amount == 0


def test_plan_works_with_tickers_as_keys() -> None:
    plan = plan_contribution(
        {"ITSA4": brl("900"), "BBAS3": brl("100")},
        {"ITSA4": Decimal(50), "BBAS3": Decimal(50)},
        brl("100"),
    )

    assert plan == {"ITSA4": brl("0.00"), "BBAS3": brl("100.00")}


def test_split_skips_the_ineligible_and_keeps_the_class_total_in_the_targets() -> None:
    # Total 400 com o aporte: cada um deveria ter 133,33. B está acima do preço teto.
    plan = split_by_weights(
        {"A": brl("100"), "B": brl("0"), "C": brl("0")},
        {"A": Decimal(1), "B": Decimal(1), "C": Decimal(1)},
        brl("300"),
        eligible={"A", "C"},
    )

    assert plan == {"A": brl("60.00"), "C": brl("240.00")}


def test_split_without_anything_missing_follows_the_weights() -> None:
    plan = split_by_weights(
        {"A": brl("1000"), "B": brl("1000")},
        {"A": Decimal(3), "B": Decimal(1)},
        brl("100"),
        eligible={"A", "B"},
    )

    assert sum((m.amount for m in plan.values()), Decimal(0)) == Decimal(100)
    assert plan["A"].amount > plan["B"].amount


def test_split_with_nobody_eligible_is_empty() -> None:
    plan = split_by_weights({"A": brl("1")}, {"A": Decimal(1)}, brl("10"), eligible=set())

    assert plan == {}


@given(
    st.lists(st.decimals(min_value=0, max_value=10_000, places=2), min_size=1, max_size=6),
    st.decimals(min_value=Decimal("0.01"), max_value=50_000, places=2),
)
def test_split_always_adds_up_to_the_amount(values: list[Decimal], amount: Decimal) -> None:
    keys = [f"T{i}" for i in range(len(values))]
    plan = split_by_weights(
        {k: brl(v) for k, v in zip(keys, values, strict=True)},
        dict.fromkeys(keys, Decimal(1)),
        brl(amount),
        eligible=set(keys),
    )

    assert sum((m.amount for m in plan.values()), Decimal(0)) == amount
    assert all(m.amount >= 0 for m in plan.values())
