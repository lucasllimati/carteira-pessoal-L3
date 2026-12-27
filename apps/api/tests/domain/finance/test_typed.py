"""O digitado que já é a linha do extrato, e a parcela digitada da mesma compra."""

from datetime import date
from decimal import Decimal

from carteira.domain.finance.typed import Entry, later_installment, same_purchase


def entry(day: int, amount: str, installment: tuple[int, int] | None = None, month: int = 11):
    return Entry(date(2026, month, day), Decimal(amount), installment)


def test_the_same_purchase_needs_the_same_amount_and_a_near_day() -> None:
    typed = [entry(10, "-50.00")]
    assert same_purchase([entry(12, "-50.00")], typed) == {0: 0}
    assert same_purchase([entry(12, "-50.01")], typed) == {}
    assert same_purchase([entry(14, "-50.00")], typed) == {}
    assert same_purchase([entry(10, "50.00")], typed) == {}


def test_two_equal_coffees_pair_one_to_one_the_nearest_first() -> None:
    lines = [entry(12, "-8.00"), entry(10, "-8.00")]
    assert same_purchase(lines, [entry(10, "-8.00")]) == {1: 0}


def test_an_installment_matches_by_its_number_even_with_other_cents() -> None:
    typed = [entry(10, "-33.34", (1, 3))]
    assert same_purchase([entry(1, "-33.33", (1, 3), month=12)], typed) == {0: 0}
    assert same_purchase([entry(10, "-33.33", (2, 3))], typed) == {}
    assert same_purchase([entry(10, "-33.34")], typed) == {}


def test_a_later_installment_finds_the_one_that_was_typed() -> None:
    typed = [entry(10, "-33.34", (1, 3))]
    # A data da compra em todas as parcelas, ou a do mês de cada uma.
    for line in (entry(10, "-33.33", (3, 3)), Entry(date(2027, 1, 10), Decimal("-33.33"), (3, 3))):
        assert later_installment([line], typed) == {0: 0}
    assert later_installment([entry(10, "-99.00", (3, 3))], typed) == {}
    assert later_installment([entry(10, "-33.34", (1, 3))], typed) == {}
