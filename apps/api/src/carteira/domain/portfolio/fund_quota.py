"""Cota diária de um fundo (informe diário da CVM): inclui PGBL e VGBL, pelo CNPJ do fundo."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Protocol

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

_CENTS = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class FundQuota:
    base_date: date
    value: Decimal  # R$ por cota


class FundQuotaProvider(Protocol):
    """A cota mais recente publicada de cada fundo, por CNPJ; vazio se não deu para buscar."""

    def quotas(self) -> Mapping[str, FundQuota]: ...


def fund_value(quota: Decimal, held: Decimal) -> Money:
    """Valor = cota x quantas a pessoa tem, em centavos (HALF_EVEN), antes do IR."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        amount = (quota * held).quantize(_CENTS, rounding=ROUND_HALF_EVEN)
    return Money(amount, Currency.BRL)
