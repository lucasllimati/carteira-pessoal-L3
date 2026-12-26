"""Que compras um resgate da caixinha pagou."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.domain.finance.box_uses import Movement, suggest_uses


def move(amount: str, day: int = 10) -> Movement:
    return Movement(uuid.uuid4(), date(2026, 11, day), Decimal(amount))


def test_the_same_amount_near_the_day() -> None:
    taken, cut, other = move("40"), move("40"), move("39.50")
    assert suggest_uses([taken], [other, cut]) == {taken.id: (cut.id,)}
    assert suggest_uses([taken], [move("40", 20)]) == {}


def test_the_exact_sum_of_some_beats_a_close_one() -> None:
    taken, a, b, close = move("300"), move("120.35"), move("179.65", 11), move("295")
    assert set(suggest_uses([taken], [close, a, b])[taken.id]) == {a.id, b.id}


def test_a_round_withdrawal_for_one_purchase() -> None:
    taken, bill = move("80"), move("79.90")
    assert suggest_uses([taken], [bill]) == {taken.id: (bill.id,)}
    # Várias que só chegam perto não bastam: seria coincidência.
    assert suggest_uses([move("100")], [move("50"), move("45")]) == {}


def test_a_purchase_pays_only_one_withdrawal_and_the_exact_one_wins() -> None:
    round_one, exact, bill = move("80", 9), move("79.90"), move("79.90")
    assert suggest_uses([round_one, exact], [bill]) == {exact.id: (bill.id,)}
