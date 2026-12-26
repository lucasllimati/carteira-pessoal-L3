"""Textos de caixinha e o valor de um reembolso."""

from decimal import Decimal

import pytest

from carteira.domain.finance.reimbursements import InvalidReimbursementError, reimbursed_amount
from carteira.domain.finance.savings import BOX_TEXTS, box_text, find_box
from carteira.domain.finance.text import normalize

OUT, IN = Decimal(-10), Decimal(10)


@pytest.mark.parametrize(
    ("text", "amount", "pattern"),
    [
        ("Aplicação RDB", OUT, "APLICACAO RDB"),
        ("Resgate RDB", IN, "RESGATE RDB"),
        ("Dinheiro guardado na Caixinha Contas", OUT, "DINHEIRO GUARDADO"),
        ("Cofrinho viagem", IN, "COFRINHO"),
        # O lado errado do texto, um resgate qualquer e um gasto comum não são caixinha.
        ("Resgate RDB", OUT, None),
        ("Resgate de fundo", IN, None),
        ("Pagamento de conta de luz", OUT, None),
    ],
)
def test_which_entries_look_like_a_box(text: str, amount: Decimal, pattern: str | None) -> None:
    box = find_box(BOX_TEXTS, normalize(text), amount)
    assert (box.pattern if box else None) == pattern


def test_a_text_the_person_wrote_is_for_both_sides() -> None:
    assert box_text("GUARDEI").side is None
    assert box_text("RESGATE RDB").side == "in"


def test_the_reimbursement_is_at_most_what_is_left_of_each_side() -> None:
    assert reimbursed_amount(Decimal(1500), Decimal(1000), None) == Decimal(1000)
    assert reimbursed_amount(Decimal(300), Decimal(1000), None) == Decimal(300)
    assert reimbursed_amount(Decimal(300), Decimal(1000), Decimal("120.50")) == Decimal("120.50")


@pytest.mark.parametrize(
    ("expense", "wanted"), [(0, None), (300, "300.01"), (300, "0"), (300, "1.001")]
)
def test_an_impossible_reimbursement_is_refused(expense: int, wanted: str | None) -> None:
    with pytest.raises(InvalidReimbursementError):
        reimbursed_amount(Decimal(expense), Decimal(1000), Decimal(wanted) if wanted else None)
