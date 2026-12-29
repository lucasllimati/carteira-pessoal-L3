"""Repetidos que já entraram: fontes diferentes, dias de folga e o que nunca é repetido."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.domain.finance.duplicates import BANK, MANUAL, Known, Pair, repeated

ACCOUNT = uuid.UUID(int=1)


def one(
    key: int,
    day: int,
    source: str,
    *,
    amount: str = "-50.00",
    text: str = "MERCADO",
    installment: tuple[int, int] | None = None,
    account: uuid.UUID = ACCOUNT,
) -> Known:
    return Known(
        uuid.UUID(int=key),
        account,
        date(2026, 11, day),
        Decimal(amount),
        source,
        text,
        installment,
    )


def pair(keep: int, drop: int) -> Pair:
    return Pair(uuid.UUID(int=keep), uuid.UUID(int=drop))


def test_the_typed_one_leaves_and_the_file_stays() -> None:
    assert repeated([one(2, 10, MANUAL), one(3, 13, "f1")]) == [pair(3, 2)]
    assert repeated([one(2, 10, MANUAL), one(3, 14, "f1")]) == []


def test_bank_and_file_only_on_the_same_day() -> None:
    assert repeated([one(2, 10, BANK), one(3, 10, "f1")]) == [pair(3, 2)]
    assert repeated([one(2, 10, BANK), one(3, 11, "f1")]) == []


def test_the_same_source_is_two_real_purchases() -> None:
    assert repeated([one(2, 10, "f1"), one(3, 10, "f1")]) == []
    assert repeated([one(2, 10, BANK), one(3, 10, BANK)]) == []


def test_two_files_cannot_be_fixed_here() -> None:
    assert repeated([one(2, 10, "f1"), one(3, 10, "f2")]) == []


def test_typed_twice_needs_the_same_day_and_text() -> None:
    assert repeated([one(2, 10, MANUAL), one(3, 10, MANUAL)]) == [pair(2, 3)]
    assert repeated([one(2, 10, MANUAL), one(3, 10, MANUAL, text="FEIRA")]) == []
    assert repeated([one(2, 10, MANUAL), one(3, 11, MANUAL)]) == []


def test_other_account_amount_or_installment_is_not_a_pair() -> None:
    base = one(2, 10, MANUAL, installment=(1, 3))
    assert repeated([base, one(3, 10, "f1", account=uuid.UUID(int=9))]) == []
    assert repeated([base, one(3, 10, "f1", amount="50.00")]) == []
    assert repeated([base, one(3, 10, "f1", installment=(2, 3))]) == []


def test_each_entry_is_in_one_pair_the_nearest() -> None:
    found = repeated([one(2, 10, MANUAL), one(3, 12, "f1"), one(4, 10, "f1")])
    assert found == [pair(4, 2)]
