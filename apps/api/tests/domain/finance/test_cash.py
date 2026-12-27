from datetime import date
from decimal import Decimal

from carteira.domain.finance.cash import Due, cash_ahead

FIRST, LAST = date(2026, 12, 20), date(2026, 12, 31)


def due(day: int, amount: str, name: str = "Conta") -> Due:
    return Due(date(2026, 12, day), Decimal(amount), name, "recurring")


def test_the_first_day_below_zero_and_how_much_is_missing() -> None:
    found = cash_ahead(
        Decimal("100.00"), [due(22, "-80.00"), due(24, "-50.00"), due(28, "-20.00")], FIRST, LAST
    )
    assert found.short_on == date(2026, 12, 24)
    assert found.missing == Decimal("50.00")  # no pior dia, não no primeiro
    assert [d.balance for d in found.days][:5] == [
        Decimal(100),
        Decimal(100),
        Decimal(20),
        Decimal(20),
        Decimal(-30),
    ]
    assert len(found.days) == 12


def test_money_that_comes_the_same_day_pays_the_bill() -> None:
    found = cash_ahead(Decimal(0), [due(22, "-80.00"), due(22, "90.00")], FIRST, LAST)
    assert (found.short_on, found.missing) == (None, Decimal(0))


def test_outside_the_window_does_not_count() -> None:
    late = Due(date(2027, 1, 1), Decimal(-500), "Aluguel", "recurring")
    found = cash_ahead(Decimal(10), [late, due(19, "-500")], FIRST, LAST)
    assert found.short_on is None


def test_already_below_zero_today() -> None:
    found = cash_ahead(Decimal("-5.00"), [], FIRST, LAST)
    assert (found.short_on, found.missing) == (FIRST, Decimal("5.00"))
