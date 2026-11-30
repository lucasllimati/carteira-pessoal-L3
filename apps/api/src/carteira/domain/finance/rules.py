"""Regras de categoria: "descrição contém X" (opcionalmente numa conta e numa faixa de
valor) leva à categoria Y.

A mais específica vence: com conta antes de sem conta, texto mais longo antes do mais
curto; no empate, a mais recente. Faixa de valor compara o valor absoluto. Categoria
escolhida à mão nunca é trocada por regra (isso fica com quem aplica).

- O texto casa com a descrição como está ou sem os números (o "aplicar a parecidos" tira
  os números que mudam a cada lançamento, então a regra precisa casar sem eles).
- `direction`: regra de categoria de gasto só pega saídas; de receita, só entradas
  (estorno entra à mão).
"""

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

from carteira.domain.finance.text import normalize

_NUMBERS = re.compile(r"\b[\d./-]*\d[\d./-]*\b")
MAX_PATTERN = 60


@dataclass(frozen=True, slots=True)
class Rule:
    id: uuid.UUID
    pattern: str  # já normalizado
    category_id: uuid.UUID
    account_id: uuid.UUID | None
    min_amount: Decimal | None
    max_amount: Decimal | None
    created_at: datetime
    direction: Literal["out", "in"] | None = None  # pelo tipo da categoria

    def matches(
        self, text: str, account_id: uuid.UUID, amount: Decimal, stripped: str | None = None
    ) -> bool:
        """`stripped`: o texto sem números, já calculado (uma vez por lançamento)."""
        if not self.pattern:
            return False
        if self.pattern not in text and self.pattern not in (
            strip_numbers(text) if stripped is None else stripped
        ):
            return False
        if (self.direction == "out" and amount > 0) or (self.direction == "in" and amount < 0):
            return False
        if self.account_id is not None and self.account_id != account_id:
            return False
        size = abs(amount)
        if self.min_amount is not None and size < self.min_amount:
            return False
        return self.max_amount is None or size <= self.max_amount


def pick(rules: Iterable[Rule], text: str, account_id: uuid.UUID, amount: Decimal) -> Rule | None:
    """A regra que decide a categoria do lançamento (`text` já normalizado)."""
    stripped = strip_numbers(text)
    found = [rule for rule in rules if rule.matches(text, account_id, amount, stripped)]
    if not found:
        return None
    return max(
        found, key=lambda r: (r.account_id is not None, len(r.pattern), r.created_at, str(r.id))
    )


def strip_numbers(text: str) -> str:
    """O texto (já normalizado) sem os números e com espaços simples."""
    return " ".join(_NUMBERS.sub(" ", text).split())


def suggest_pattern(description: str) -> str:
    """O texto da regra para "aplicar a parecidos": a descrição sem os números que mudam
    a cada lançamento (parcela, data, código). Se só houver números, fica a descrição."""
    text = normalize(description)
    return (strip_numbers(text) or text)[:MAX_PATTERN].strip()
