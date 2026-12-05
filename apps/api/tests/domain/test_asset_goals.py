"""Metas por ativo: quantidade ou valor, em etapas."""

from decimal import Decimal

import pytest

from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.asset_goals import (
    GoalKind,
    InvalidGoalError,
    goal_progress,
    validate_steps,
)


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def steps(*values: str) -> tuple[Decimal, ...]:
    return tuple(Decimal(value) for value in values)


def test_the_active_step_is_the_first_one_not_reached() -> None:
    progress = goal_progress(
        GoalKind.VALUE,
        steps("5000", "10000", "20000"),
        quantity=Decimal(600),
        value=brl("6000"),
        price=brl("10"),
    )

    assert [(s.target, s.reached) for s in progress.steps] == [
        (Decimal(5000), True),
        (Decimal(10000), False),
        (Decimal(20000), False),
    ]
    assert (progress.current, progress.active, progress.done) == (
        Decimal(6000),
        Decimal(10000),
        False,
    )
    assert progress.progress_pct == Decimal(60)
    assert progress.missing == Decimal(4000)
    assert progress.missing_quantity == Decimal(400)
    assert progress.missing_cost == brl("4000")


def test_the_units_missing_for_a_value_round_up() -> None:
    progress = goal_progress(
        GoalKind.VALUE, steps("100"), quantity=Decimal(3), value=brl("30"), price=brl("9.99")
    )

    assert progress.missing_quantity == Decimal(8)  # 70 / 9,99 = 7,007


def test_a_quantity_goal_prices_the_missing_units() -> None:
    progress = goal_progress(
        GoalKind.QUANTITY, steps("150"), quantity=Decimal(50), value=brl("500"), price=brl("10.5")
    )

    assert (progress.current, progress.active) == (Decimal(50), Decimal(150))
    assert (progress.missing, progress.missing_quantity) == (Decimal(100), Decimal(100))
    assert progress.missing_cost == brl("1050")


def test_every_step_reached_is_done() -> None:
    progress = goal_progress(
        GoalKind.QUANTITY, steps("10", "20"), quantity=Decimal(25), value=None, price=brl("2")
    )

    assert (progress.done, progress.active, progress.progress_pct) == (True, None, Decimal(100))
    assert (progress.missing, progress.missing_quantity) == (Decimal(0), Decimal(0))
    assert progress.missing_cost == brl("0")


def test_a_value_reached_to_the_cent_counts() -> None:
    progress = goal_progress(
        GoalKind.VALUE,
        steps("1000"),
        quantity=Decimal(3),
        value=brl("999.9999999999999999999999999999999"),
        price=brl("333.33"),
    )

    assert progress.done


def test_without_a_price_a_value_goal_of_a_held_asset_is_unknown() -> None:
    progress = goal_progress(
        GoalKind.VALUE, steps("5000"), quantity=Decimal(10), value=None, price=None
    )

    assert (progress.current, progress.active, progress.progress_pct) == (None, None, None)
    assert (progress.missing, progress.missing_cost, progress.done) == (None, None, False)


def test_an_asset_no_longer_held_starts_the_value_goal_from_zero() -> None:
    progress = goal_progress(
        GoalKind.VALUE, steps("5000"), quantity=Decimal(0), value=None, price=None
    )

    assert (progress.current, progress.active, progress.progress_pct) == (
        Decimal(0),
        Decimal(5000),
        Decimal(0),
    )
    assert progress.missing_quantity is None


def test_a_quantity_goal_works_without_a_price() -> None:
    progress = goal_progress(
        GoalKind.QUANTITY, steps("100"), quantity=Decimal(40), value=None, price=None
    )

    assert (progress.progress_pct, progress.missing_quantity) == (Decimal(40), Decimal(60))
    assert progress.missing_cost is None


def test_valid_steps_are_returned_in_order() -> None:
    assert validate_steps(GoalKind.VALUE, steps("5000", "10000.50")) == steps("5000", "10000.50")


@pytest.mark.parametrize(
    ("kind", "values"),
    [
        (GoalKind.QUANTITY, ()),
        (GoalKind.QUANTITY, ("0",)),
        (GoalKind.QUANTITY, ("-5",)),
        (GoalKind.QUANTITY, ("10", "10")),
        (GoalKind.QUANTITY, ("20", "10")),
        (GoalKind.QUANTITY, tuple(str(n) for n in range(1, 12))),
        (GoalKind.QUANTITY, ("1.00000000001",)),
        (GoalKind.VALUE, ("1.001",)),
        (GoalKind.VALUE, ("1000000000000000",)),
        (GoalKind.VALUE, ("NaN",)),
        (GoalKind.VALUE, ("Infinity",)),
    ],
)
def test_invalid_steps_are_refused(kind: GoalKind, values: tuple[str, ...]) -> None:
    with pytest.raises(InvalidGoalError):
        validate_steps(kind, steps(*values))
