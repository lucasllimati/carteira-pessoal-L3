"""Qual divisão de sempre vale e quanto é da pessoa."""

import uuid
from decimal import Decimal

from carteira.domain.finance.splits import SplitRule, own_part, rule_for

CARD = uuid.uuid4()


def _rule(pattern: str | None, account: uuid.UUID | None) -> SplitRule:
    return SplitRule(uuid.uuid4(), "Bia", pattern, account, Decimal(50))


def test_the_most_specific_split_wins() -> None:
    card, store, both = _rule(None, CARD), _rule("MERCADO", None), _rule("MERCADO", CARD)
    assert rule_for([card, store, both], "MERCADO X", CARD) == both
    assert rule_for([card, store], "MERCADO X", CARD) == store
    assert rule_for([card, store], "POSTO", CARD) == card
    assert rule_for([card, store], "POSTO", uuid.uuid4()) is None


def test_the_own_part_is_rounded_and_never_the_whole() -> None:
    assert own_part(Decimal("10.01"), Decimal(50)) == Decimal("5.00")
    assert own_part(Decimal("0.01"), Decimal("99.99")) is None
    assert own_part(Decimal("90.00"), Decimal(0)) == Decimal("0.00")
