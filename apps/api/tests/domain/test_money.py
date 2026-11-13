from decimal import Decimal

import pytest

from carteira.domain.errors import CurrencyMismatchError, InvalidAmountError
from carteira.domain.money import Currency, Money


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def usd(amount: str) -> Money:
    return Money(Decimal(amount), Currency.USD)


def test_adds_amounts_in_same_currency() -> None:
    assert brl("10.10") + brl("0.20") == brl("10.30")


def test_subtracts_amounts_in_same_currency() -> None:
    assert brl("10") - brl("2.5") == brl("7.5")


def test_multiplies_by_decimal_factor() -> None:
    assert brl("2.50") * Decimal("3") == brl("7.50")


def test_zero_is_neutral_for_addition() -> None:
    assert Money.zero(Currency.USD) + usd("3") == usd("3")


def test_adding_different_currencies_raises() -> None:
    with pytest.raises(CurrencyMismatchError):
        brl("1") + usd("1")


def test_subtracting_different_currencies_raises() -> None:
    with pytest.raises(CurrencyMismatchError):
        brl("1") - usd("1")


@pytest.mark.parametrize("amount", [1.5, 1, "1.5"])
def test_rejects_amount_that_is_not_decimal(amount: object) -> None:
    with pytest.raises(InvalidAmountError):
        Money(amount, Currency.BRL)  # type: ignore[arg-type]


@pytest.mark.parametrize("amount", ["NaN", "Infinity", "-Infinity"])
def test_rejects_non_finite_amount(amount: str) -> None:
    with pytest.raises(InvalidAmountError):
        Money(Decimal(amount), Currency.BRL)


def test_rejects_float_factor() -> None:
    with pytest.raises(InvalidAmountError):
        brl("1") * 1.5  # type: ignore[operator]
