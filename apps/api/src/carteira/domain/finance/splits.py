"""Divisão de sempre: qual regra vale para um gasto novo e quanto dele é da pessoa."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

CENT = Decimal("0.01")
WHOLE = Decimal(100)


@dataclass(frozen=True, slots=True)
class SplitRule:
    id: uuid.UUID
    who: str
    pattern: str | None  # texto normalizado; nulo: qualquer compra da conta
    account_id: uuid.UUID | None
    own_pct: Decimal

    def matches(self, text: str, account_id: uuid.UUID) -> bool:
        return (self.account_id is None or self.account_id == account_id) and (
            self.pattern is None or self.pattern in text
        )


def rule_for(rules: Sequence[SplitRule], text: str, account_id: uuid.UUID) -> SplitRule | None:
    """A mais específica: com loja antes de sem, o texto mais longo, com cartão antes de sem."""
    found = [rule for rule in rules if rule.matches(text, account_id)]
    return max(
        found,
        key=lambda r: (len(r.pattern or ""), r.account_id is not None, str(r.id)),
        default=None,
    )


def own_part(paid: Decimal, own_pct: Decimal) -> Decimal | None:
    """Quanto é da pessoa. Nulo: arredondado, não sobra nada para a outra."""
    own = (paid * own_pct / WHOLE).quantize(CENT, ROUND_HALF_EVEN)
    return own if own < paid else None
