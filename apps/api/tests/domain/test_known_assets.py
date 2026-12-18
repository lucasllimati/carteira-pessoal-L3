"""Cadastro de ativos conhecidos (lista fixa, revisável): ETFs, cripto, FIIs e Fiagros."""

import pytest

from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.cnpj import clean_cnpj
from carteira.domain.portfolio.known_assets import FUND_CNPJS, KnownAsset, known_asset
from carteira.domain.portfolio.profile import Region

BRL, USD = Currency.BRL, Currency.USD


def test_a_brazilian_etf_of_a_foreign_index_is_international() -> None:
    assert known_asset("IVVB11", AssetClass.ETFS, BRL) == KnownAsset(
        "Ações Estados Unidos", "S&P 500", region=Region.INTERNACIONAL
    )
    assert known_asset("BOVA11", AssetClass.ETFS, BRL) == KnownAsset("Ações Brasil", "Ibovespa")


def test_a_us_etf_has_its_manager() -> None:
    assert known_asset("VOO", AssetClass.ETFS_EXTERIOR, USD) == KnownAsset(
        "Ações Estados Unidos", "S&P 500", "Vanguard"
    )


def test_crypto_in_any_currency() -> None:
    assert known_asset("BTC-USD", AssetClass.CRIPTO, USD) == KnownAsset("Criptoativos", "Bitcoin")
    assert known_asset("ETH", AssetClass.CRIPTO, BRL) == KnownAsset("Criptoativos", "Ethereum")


def test_fiis_and_fiagros_come_from_their_list() -> None:
    assert known_asset("HGLG11", AssetClass.FIIS, BRL) == KnownAsset("Tijolo", "Logística")
    assert known_asset("KNCA11", AssetClass.FIIS, BRL) == KnownAsset(
        "Fiagro", "Recebíveis do agro (CRA)"
    )


@pytest.mark.parametrize(
    ("ticker", "asset_class", "currency"),
    [
        ("ZZZZ11", AssetClass.FIIS, BRL),
        ("ITSA4", AssetClass.ACOES, BRL),
        ("AAPL", AssetClass.STOCKS, USD),
        ("BOVA11", AssetClass.ETFS, USD),  # a lista dos EUA não tem esse código
    ],
)
def test_an_unknown_asset_has_no_suggestion(
    ticker: str, asset_class: AssetClass, currency: Currency
) -> None:
    assert known_asset(ticker, asset_class, currency) is None


def test_every_fund_code_has_a_cnpj_with_14_digits() -> None:
    assert FUND_CNPJS["BOVA"] == "10406511000161"
    assert FUND_CNPJS["KNCA"] == "41745701000137"
    assert all(len(code) == 4 for code in FUND_CNPJS)
    assert all(len(cnpj) == 14 and cnpj.isdigit() for cnpj in FUND_CNPJS.values())
    # Vão direto para o cadastro (ficha do IRPF): dígitos verificadores conferidos.
    assert all(clean_cnpj(cnpj) == cnpj for cnpj in FUND_CNPJS.values())
    assert len(set(FUND_CNPJS.values())) == len(FUND_CNPJS)  # um fundo, um código
