"""Aluguel de ações: o que segue emprestado e o rendimento por ano."""

from datetime import date
from decimal import Decimal

from carteira.domain.lending import LendingRecord, open_contracts, yearly_totals


def record(
    ref: str = "a",
    settled_on: date = date(2026, 3, 20),
    still: int = 0,
    gross: str = "10.00",
    *,
    lender: bool = True,
) -> LendingRecord:
    return LendingRecord(
        ref=ref,
        lender=lender,
        ticker="WXYZ3",
        due_on=date(2026, 6, 1),
        settled_on=settled_on,
        rate=Decimal("5.2"),
        open=still,
        gross=Decimal(gross),
        withheld=Decimal("-2.25"),
        net=Decimal("7.75"),
    )


def test_the_latest_settlement_of_a_contract_says_what_is_still_lent() -> None:
    records = [
        record("a", date(2026, 3, 10), still=100),
        record("a", date(2026, 4, 10), still=40),
        record("b", date(2026, 3, 1), still=50),
        record("b", date(2026, 5, 1), still=0),
    ]

    assert [(r.ref, r.open) for r in open_contracts(records)] == [("a", 40)]


def test_two_settlements_on_the_same_day_keep_the_smallest_remainder() -> None:
    records = [record("a", still=10), record("a", still=60)]

    assert [r.open for r in open_contracts(records)] == [10]


def test_yearly_totals_add_only_what_was_lent_with_the_tax_as_a_positive_amount() -> None:
    records = [
        record("a", date(2026, 3, 10), gross="10.00"),
        record("b", date(2026, 12, 31), gross="5.50"),
        record("c", date(2025, 7, 1), gross="1.00"),
        record("d", date(2026, 3, 10), gross="99.00", lender=False),
    ]

    found = [(t.year, t.count, t.gross, t.withheld, t.net) for t in yearly_totals(records)]

    assert found == [
        (2026, 2, Decimal("15.50"), Decimal("4.50"), Decimal("15.50")),
        (2025, 1, Decimal("1.00"), Decimal("2.25"), Decimal("7.75")),
    ]
