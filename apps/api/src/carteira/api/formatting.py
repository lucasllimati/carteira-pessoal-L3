"""Números na borda HTTP: sempre string decimal, com arredondamento explícito.

Regra money-and-dates: arredondar só na borda (exibição), com modo explícito
(`ROUND_HALF_EVEN`), dentro do contexto decimal do domínio.
"""

from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Money

_CENTS = Decimal("0.01")


def cents(value: Decimal) -> str:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return str(value.quantize(_CENTS, rounding=ROUND_HALF_EVEN))


def money_out(money: Money) -> str:
    return cents(money.amount)


def pct_out(value: Decimal | None) -> str | None:
    return None if value is None else cents(value)


_INDEX = Decimal("0.0001")


def index(value: Decimal) -> str:
    """Índice em base 100 (rentabilidade, ADR 0015) com 4 casas."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return str(value.quantize(_INDEX, rounding=ROUND_HALF_EVEN))


def index_out(value: Decimal | None) -> str | None:
    return None if value is None else index(value)


def plain(value: Decimal) -> str:
    """Quantidade sem expoente nem zeros à direita ("100", "0.0000001")."""
    return format(value.normalize(), "f")
