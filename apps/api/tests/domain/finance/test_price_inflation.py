"""Inflação dos preços (ADR 0061): grupos, peso da pessoa e cesta encadeada."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.price_inflation import (
    BasketItem,
    GroupPrices,
    PriceGroup,
    basket_index,
    group_of,
    own_prices,
)

NOV, DEC, JAN = (YearMonth(2026, 11), YearMonth(2026, 12), YearMonth(2027, 1))


@pytest.mark.parametrize(
    ("name", "group"),
    [
        ("Mercado", PriceGroup.FOOD),
        ("Alimentação", PriceGroup.FOOD),
        ("Contas da casa", PriceGroup.HOUSING),
        ("Gás", PriceGroup.HOUSING),
        ("Gastos gerais", PriceGroup.GENERAL),
        ("Cuidados pessoais", PriceGroup.HEALTH),
        ("Pets", PriceGroup.PERSONAL),
        ("Internet de casa", PriceGroup.COMMUNICATION),
        ("Outros", PriceGroup.GENERAL),
        (None, PriceGroup.GENERAL),
    ],
)
def test_the_group_comes_from_the_name(name: str | None, group: PriceGroup) -> None:
    assert group_of(name) is group


def prices(year: str) -> GroupPrices:
    return GroupPrices(Decimal(0), Decimal(year), Decimal(10))


def test_own_weights_replace_the_official_ones() -> None:
    official = {PriceGroup.FOOD: prices("8"), PriceGroup.TRANSPORT: prices("2")}
    spent = {
        PriceGroup.FOOD: Decimal(300),
        PriceGroup.TRANSPORT: Decimal(100),
        PriceGroup.HEALTH: Decimal(-5),  # só estorno: não conta
    }
    own = own_prices(spent, official)
    assert own is not None
    assert own.pct == Decimal("6.5")  # 75% x 8 + 25% x 2
    assert own.shares == {PriceGroup.FOOD: Decimal(75), PriceGroup.TRANSPORT: Decimal(25)}


def test_no_spending_or_a_missing_group_gives_nothing() -> None:
    assert own_prices({}, {PriceGroup.FOOD: prices("8")}) is None
    assert own_prices({PriceGroup.FOOD: Decimal(1)}, {}) is None


def item(name: str, quantity: str, *prices: tuple[date, str]) -> BasketItem:
    return BasketItem(name, Decimal(quantity), [(day, Decimal(price)) for day, price in prices])


def test_the_basket_weighs_by_quantity_and_repeats_the_last_price() -> None:
    points = basket_index(
        [
            item("Arroz", "2", (date(2026, 11, 5), "20"), (date(2026, 12, 9), "25")),
            item("Sabão", "1", (date(2026, 11, 20), "10")),
        ],
        JAN,
    )
    assert [(p.month, p.index, p.cost) for p in points] == [
        (NOV, Decimal(100), Decimal(50)),
        (DEC, Decimal(120), Decimal(60)),
        (JAN, Decimal(120), Decimal(60)),
    ]


def test_a_new_product_does_not_move_the_index() -> None:
    points = basket_index(
        [
            item("Arroz", "1", (date(2026, 11, 5), "20")),
            item("Azeite", "1", (date(2026, 12, 5), "50"), (date(2027, 1, 5), "64")),
        ],
        JAN,
    )
    assert [p.index for p in points] == [Decimal(100), Decimal(100), Decimal(120)]
    assert basket_index([], JAN) == []
