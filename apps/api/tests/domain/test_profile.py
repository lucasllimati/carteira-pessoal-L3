"""Cadastro do ativo: região automática e limpeza dos textos (setor, segmento, gestora)."""

import pytest

from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.profile import (
    MAX_MANAGER,
    MAX_SECTOR,
    InvalidProfileError,
    Region,
    clean_label,
    default_region,
)


@pytest.mark.parametrize(
    ("asset_class", "currency", "region"),
    [
        (AssetClass.ACOES, Currency.BRL, Region.NACIONAL),
        (AssetClass.FIIS, Currency.BRL, Region.NACIONAL),
        (AssetClass.ETFS, Currency.BRL, Region.NACIONAL),
        (AssetClass.BDRS, Currency.BRL, Region.INTERNACIONAL),
        (AssetClass.STOCKS, Currency.USD, Region.INTERNACIONAL),
        (AssetClass.ETFS_EXTERIOR, Currency.USD, Region.INTERNACIONAL),
        (AssetClass.REITS, Currency.USD, Region.INTERNACIONAL),
        (AssetClass.RENDA_FIXA, Currency.BRL, Region.NACIONAL),
        (AssetClass.CAIXA, Currency.USD, Region.INTERNACIONAL),
    ],
)
def test_region_follows_the_currency_and_the_class(
    asset_class: AssetClass, currency: Currency, region: Region
) -> None:
    assert default_region(asset_class, currency) is region


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("  Financeiro  ", "Financeiro"),
        ("Holdings   Diversificadas", "Holdings Diversificadas"),
        ("", None),
        ("   ", None),
        (None, None),
        ("Kinea Investimentos", "Kinea Investimentos"),
    ],
)
def test_labels_are_trimmed_and_empty_is_none(raw: str | None, clean: str | None) -> None:
    assert clean_label(raw, MAX_MANAGER) == clean


@pytest.mark.parametrize(
    "raw", ["Fin\nanceiro", "a\x00b", "a\u202eb", "a\ud800b", "a\ue000b", "x" * (MAX_SECTOR + 1)]
)
def test_control_characters_and_long_labels_are_refused(raw: str) -> None:
    with pytest.raises(InvalidProfileError):
        clean_label(raw, MAX_SECTOR)
