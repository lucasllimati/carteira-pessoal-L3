"""Provento por cota: o total vem da posição na data com e acompanha a correção do passado."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.income import (
    IncomeEvent,
    IncomeKind,
    PerShareRow,
    per_share_amount,
    rescale,
)
from carteira.domain.money import Currency, Money


def _event(**changes: object) -> IncomeEvent:
    fields: dict[str, object] = {
        "pay_date": date(2020, 6, 15),
        "ticker": "HGLG11",
        "kind": IncomeKind.FII_INCOME,
        "amount": Money(Decimal("11.00"), Currency.BRL),
        "ex_date": date(2020, 5, 29),
        "quantity": Decimal(10),
        "per_share": Decimal("1.10"),
    }
    fields.update(changes)
    return IncomeEvent(**fields)  # type: ignore[arg-type]


def _row(quantity: str, amount: str, per_share: str = "1.10", **changes: object) -> PerShareRow:
    fields: dict[str, object] = {
        "id": uuid.uuid4(),
        "ticker": "HGLG11",
        "ex_date": date(2020, 5, 29),
        "per_share": Decimal(per_share),
        "quantity": Decimal(quantity),
        "amount": Decimal(amount),
    }
    fields.update(changes)
    return PerShareRow(**fields)  # type: ignore[arg-type]


def test_amount_is_per_share_times_quantity_in_cents_half_even() -> None:
    assert per_share_amount(Decimal("1.10"), Decimal(1000)) == Decimal("1100.00")
    assert per_share_amount(Decimal("0.125"), Decimal(1)) == Decimal("0.12")  # par
    assert per_share_amount(Decimal("0.135"), Decimal(1)) == Decimal("0.14")
    assert per_share_amount(Decimal("0.0912345678"), Decimal("3.5")) == Decimal("0.32")


@given(
    per_share=st.decimals(min_value="0.0000000001", max_value="1000", places=10),
    quantity=st.integers(min_value=1, max_value=10**7),
)
def test_amount_never_drifts_more_than_half_a_cent(per_share: Decimal, quantity: int) -> None:
    exact = per_share * quantity
    assert abs(per_share_amount(per_share, Decimal(quantity)) - exact) <= Decimal("0.005")


def test_event_with_per_share_needs_ex_date_and_quantity() -> None:
    assert _event().per_share == Decimal("1.10")
    with pytest.raises(InvalidTransactionError, match="data com"):
        _event(ex_date=None)
    with pytest.raises(InvalidTransactionError, match="quantidade"):
        _event(quantity=None)


@pytest.mark.parametrize("bad", [Decimal(0), Decimal(-1), Decimal("NaN"), Decimal("Infinity")])
def test_per_share_must_be_positive(bad: Decimal) -> None:
    with pytest.raises(InvalidTransactionError, match="por cota"):
        _event(per_share=bad)


def test_event_without_per_share_is_unchanged() -> None:
    assert _event(per_share=None, ex_date=None, quantity=None).per_share is None


def test_rescale_follows_the_corrected_position() -> None:
    """O exemplo do dono: 10 cotas viram 1000 em 2020; o rendimento passa a contar 1000."""
    row = _row("10", "11.00")
    plan = rescale([row], {("HGLG11", date(2020, 5, 29)): Decimal(1000)})
    [change] = plan.changes
    assert (change.id, change.quantity) == (row.id, Decimal(1000))
    assert change.amount == Decimal("1100.00")
    assert plan.without_position == []


def test_rescale_leaves_rows_that_already_match() -> None:
    plan = rescale([_row("10", "11.00")], {("HGLG11", date(2020, 5, 29)): Decimal(10)})
    assert plan.changes == []
    assert plan.without_position == []


def test_rescale_keeps_the_row_when_the_position_disappears() -> None:
    """Sem cotas na data com: o provento fica como estava e vira aviso, não some."""
    row = _row("10", "11.00")
    plan = rescale([row], {})
    assert plan.changes == []
    assert plan.without_position == [row.id]


def test_rescale_uses_each_row_own_date_and_ticker() -> None:
    may = _row("10", "11.00")
    june = _row("10", "11.00", ex_date=date(2020, 6, 30))
    other = _row("5", "5.00", per_share="1.00", ticker="KNRI11")
    held = {
        ("HGLG11", date(2020, 5, 29)): Decimal(10),
        ("HGLG11", date(2020, 6, 30)): Decimal(1000),
        ("KNRI11", date(2020, 5, 29)): Decimal(5),
    }
    plan = rescale([may, june, other], held)
    assert [(c.id, c.amount) for c in plan.changes] == [(june.id, Decimal("1100.00"))]


def test_a_total_that_rounds_to_zero_keeps_the_row() -> None:
    row = PerShareRow(
        uuid.uuid4(), "HGLG11", date(2020, 5, 29), Decimal("0.001"), Decimal(10), Decimal("0.01")
    )

    plan = rescale([row], {("HGLG11", date(2020, 5, 29)): Decimal(1)})

    assert plan.changes == []
    assert plan.without_position == [row.id]
