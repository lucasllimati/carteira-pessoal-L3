"""Dinheiro com moeda: `Decimal` sempre, nunca float; moedas nunca se misturam."""

from dataclasses import dataclass
from decimal import (
    ROUND_HALF_EVEN,
    Context,
    Decimal,
    DivisionByZero,
    InvalidOperation,
    Overflow,
    localcontext,
)
from enum import StrEnum
from typing import Self

from carteira.domain.errors import CurrencyMismatchError, InvalidAmountError

# Contexto único das contas do domínio: 34 dígitos significativos (decimal128),
# arredondamento bancário e erro em operação inválida, divisão por zero e overflow.
# Assim o resultado não depende do contexto decimal de quem chama.
DOMAIN_DECIMAL_CONTEXT = Context(
    prec=34,
    rounding=ROUND_HALF_EVEN,
    traps=[InvalidOperation, DivisionByZero, Overflow],
)


class Currency(StrEnum):
    BRL = "BRL"
    USD = "USD"


@dataclass(frozen=True, slots=True)
class Money:
    amount: Decimal
    currency: Currency

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Decimal):
            raise InvalidAmountError("Valor monetário deve ser Decimal.")
        if not self.amount.is_finite():
            raise InvalidAmountError("Valor monetário deve ser finito.")
        try:
            object.__setattr__(self, "currency", Currency(self.currency))
        except ValueError:
            raise InvalidAmountError("Moeda desconhecida.") from None

    @classmethod
    def zero(cls, currency: Currency) -> Self:
        return cls(Decimal(0), currency)

    def __add__(self, other: "Money") -> "Money":
        self._require_same_currency(other)
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._require_same_currency(other)
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return Money(self.amount - other.amount, self.currency)

    def __mul__(self, factor: Decimal) -> "Money":
        if not isinstance(factor, Decimal):
            raise InvalidAmountError("Fator de multiplicação deve ser Decimal.")
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return Money(self.amount * factor, self.currency)

    def _require_same_currency(self, other: "Money") -> None:
        if other.currency != self.currency:
            raise CurrencyMismatchError(
                f"Não é possível operar {self.currency} com {other.currency}."
            )
