"""Dinheiro com moeda: `Decimal` sempre, nunca float; moedas nunca se misturam."""

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Self

from carteira.domain.errors import CurrencyMismatchError, InvalidAmountError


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

    @classmethod
    def zero(cls, currency: Currency) -> Self:
        return cls(Decimal(0), currency)

    def __add__(self, other: "Money") -> "Money":
        self._require_same_currency(other)
        return Money(self.amount + other.amount, self.currency)

    def __sub__(self, other: "Money") -> "Money":
        self._require_same_currency(other)
        return Money(self.amount - other.amount, self.currency)

    def __mul__(self, factor: Decimal) -> "Money":
        if not isinstance(factor, Decimal):
            raise InvalidAmountError("Fator de multiplicação deve ser Decimal.")
        return Money(self.amount * factor, self.currency)

    def _require_same_currency(self, other: "Money") -> None:
        if other.currency != self.currency:
            raise CurrencyMismatchError(
                f"Não é possível operar {self.currency} com {other.currency}."
            )
