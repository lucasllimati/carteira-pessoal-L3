"""Visão consolidada da família: soma por moeda e classe, sem câmbio."""

from decimal import Decimal

from carteira.domain.family import ClassAmount, sum_by_class
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass


def brl(value: str) -> Money:
    return Money(Decimal(value), Currency.BRL)


def usd(value: str) -> Money:
    return Money(Decimal(value), Currency.USD)


def test_sum_by_class_adds_the_same_class_and_keeps_currencies_apart() -> None:
    items = [
        ClassAmount(AssetClass.FIIS, brl("100.00")),
        ClassAmount(AssetClass.ACOES, brl("50.10")),
        ClassAmount(AssetClass.FIIS, brl("0.90")),
        ClassAmount(AssetClass.STOCKS, usd("10.00")),
    ]

    result = sum_by_class(items)

    assert result == [
        ClassAmount(AssetClass.ACOES, brl("50.10")),
        ClassAmount(AssetClass.FIIS, brl("100.90")),
        ClassAmount(AssetClass.STOCKS, usd("10.00")),
    ]


def test_sum_by_class_drops_classes_that_end_at_zero() -> None:
    result = sum_by_class([ClassAmount(AssetClass.ACOES, brl("0.00"))])

    assert result == []


def test_sum_by_class_of_nothing_is_empty() -> None:
    assert sum_by_class([]) == []
