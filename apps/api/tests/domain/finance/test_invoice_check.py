"""Onde pode estar a diferença da fatura."""

import uuid
from decimal import Decimal

from carteira.domain.finance.invoice_check import Purchase, hints


def _buy(text: str, amount: str) -> Purchase:
    return Purchase(uuid.uuid4(), text, Decimal(amount))


def test_the_bank_charges_more() -> None:
    near = _buy("LOJA", "-50.00")
    found = hints(Decimal("50.00"), [], [near], [("TENIS", Decimal("-50.00"))])
    assert [h.kind for h in found] == ["installment", "neighbor"]
    assert found[1].id == near.id


def test_the_app_adds_more() -> None:
    twice = [_buy("LOJA", "-50.00"), _buy("LOJA", "-50.00")]
    once = _buy("OUTRA", "-50.00")
    kinds = [h.kind for h in hints(Decimal("-50.00"), [*twice, once], [], [])]
    assert kinds == ["repeated", "repeated", "extra"]
    assert hints(Decimal(0), twice, [], []) == []
