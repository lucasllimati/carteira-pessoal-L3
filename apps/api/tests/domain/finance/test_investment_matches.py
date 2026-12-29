"""O lançamento do banco que é o provento, o DARF ou o aporte."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.domain.finance.investment_matches import (
    BankEntry,
    income_payment,
    match,
    match_incomes,
    to_broker,
)

DAY = date(2026, 11, 10)


def _entry(amount: str, day: int) -> BankEntry:
    return BankEntry(uuid.uuid4(), "", Decimal(amount), date(2026, 11, day))


def test_only_the_exact_value_near_the_day() -> None:
    good, late, other = _entry("10.00", 11), _entry("10.00", 20), _entry("10.01", 10)
    assert match([income_payment("a", Decimal("10.00"), DAY)], [late, other, good]) == {
        "a": good.id
    }
    assert match([income_payment("a", Decimal("10.00"), DAY)], [late, other]) == {}


def test_two_equal_payments_need_two_entries() -> None:
    pays = [income_payment(key, Decimal("10.00"), DAY) for key in "ab"]
    first, second = _entry("10.00", 10), _entry("10.00", 11)
    assert set(match(pays, [first, second]).values()) == {first.id, second.id}
    assert len(match(pays, [first])) == 1


def test_the_whole_day_may_come_as_one_entry() -> None:
    pays = [income_payment("a", Decimal("10.00"), DAY), income_payment("b", Decimal("5.50"), DAY)]
    total = _entry("15.50", 10)
    assert match_incomes(pays, [total]) == {"a": total.id, "b": total.id}


def test_a_broker_in_the_text() -> None:
    assert to_broker("PIX ENVIADO XP INVESTIMENTOS CCTVM")
    assert not to_broker("PADARIA CLEARWATER")
