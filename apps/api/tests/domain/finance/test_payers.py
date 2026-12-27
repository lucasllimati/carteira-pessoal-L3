from datetime import date
from decimal import Decimal
from uuid import UUID

from carteira.domain.finance.payers import Credit, Owed, payments

SINCE = date(2026, 11, 1)


def key(number: int) -> UUID:
    return UUID(int=number)


def owed(number: int, who: str, amount: str, *, partial: bool = True) -> Owed:
    return Owed(key(number), who, Decimal(amount), SINCE, partial)


def credit(number: int, text: str, amount: str, day: date = date(2026, 11, 10)) -> Credit:
    return Credit(key(number), text, Decimal(amount), day)


def test_the_name_in_the_bank_text_points_at_who_owes() -> None:
    found = payments(
        [owed(1, "João", "50.00"), owed(2, "Bia Souza", "30.00")],
        [
            credit(11, "Pix recebido - JOAO DA SILVA", "50.00"),
            credit(12, "Pix recebido - BIA LIMA", "30.00"),  # outra Bia
        ],
    )
    assert found == {key(1): key(11)}


def test_a_part_is_accepted_but_never_more_than_is_missing() -> None:
    assert payments([owed(1, "Ana", "50.00")], [credit(11, "ANA", "20.00")]) == {key(1): key(11)}
    assert payments([owed(1, "Ana", "50.00")], [credit(11, "ANA", "50.01")]) == {}
    whole = owed(1, "Ana", "50.00", partial=False)
    assert payments([whole], [credit(11, "ANA", "20.00")]) == {}


def test_the_exact_amount_wins_and_an_entry_serves_one() -> None:
    entries = [credit(11, "ANA", "20.00"), credit(12, "ANA", "50.00", date(2026, 11, 20))]
    assert payments([owed(1, "Ana", "50.00")], entries) == {key(1): key(12)}
    two = [owed(1, "Ana", "20.00"), owed(2, "Ana", "20.00")]
    assert len(payments(two, entries[:1])) == 1


def test_before_the_debt_or_part_of_a_word_is_not_it() -> None:
    assert payments([owed(1, "Ana", "9.00")], [credit(11, "ANA", "9.00", date(2026, 10, 1))]) == {}
    assert payments([owed(1, "Ana", "9.00")], [credit(11, "MARIANA", "9.00")]) == {}
    assert payments([owed(1, "J", "9.00")], [credit(11, "J SILVA", "9.00")]) == {}
