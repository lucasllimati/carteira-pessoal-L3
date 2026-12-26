"""Lucro por ação: unidade da quantidade de ações e composição das units."""

from decimal import Decimal

import pytest

from carteira.domain.portfolio.company_report import share_scale, shares_in


@pytest.mark.parametrize(
    ("shares", "declared", "scale"),
    [
        ("1000000", ["2.00"], "1"),
        ("1000", ["2.00"], "1000"),
        ("1000", ["0", "1.90"], "1000"),  # zerado é campo vazio; a média de ações difere pouco
        ("1000", ["-2.00"], None),  # lucro declarado como prejuízo: não confere
        ("1000", ["35"], None),
        ("1000", [], None),
        ("0", ["2.00"], None),
    ],
)
def test_the_declared_profit_per_share_tells_the_unit(
    shares: str, declared: list[str], scale: str | None
) -> None:
    found = share_scale(Decimal(2_000_000), Decimal(shares), map(Decimal, declared))

    assert found == (None if scale is None else Decimal(scale))


def test_a_loss_is_checked_like_a_profit() -> None:
    assert share_scale(Decimal(-2_000_000), Decimal(1000), [Decimal(-2)]) == 1000
    assert share_scale(Decimal(0), Decimal(1000), [Decimal(2)]) is None


@pytest.mark.parametrize(
    ("ticker", "shares"),
    [("ZZZZ3", 1), ("ZZZZ4", 1), ("TAEE11", 3), ("SANB11", 2), ("IGTI11", None), ("ZZZZ34", None)],
)
def test_shares_in_each_code(ticker: str, shares: int | None) -> None:
    assert shares_in(ticker) == shares
