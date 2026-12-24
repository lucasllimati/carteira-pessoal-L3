import pytest

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import (
    AssetClass,
    classes_for,
    require_class_for_currency,
    suggest_asset_class,
)


@pytest.mark.parametrize(
    ("ticker", "expected"),
    [
        ("ITSA4", AssetClass.ACOES),
        ("PETR3", AssetClass.ACOES),
        ("BBAS3", AssetClass.ACOES),
        ("SAPR4", AssetClass.ACOES),
        ("MXRF11", AssetClass.FIIS),
        ("HGLG11", AssetClass.FIIS),
        ("BOVA11", AssetClass.ETFS),
        ("IVVB11", AssetClass.ETFS),
        ("TAEE11", AssetClass.ACOES),
        ("KLBN11", AssetClass.ACOES),
        ("AAPL34", AssetClass.BDRS),
        ("NUBR33", AssetClass.BDRS),
        ("MXRF12", AssetClass.OUTROS),
    ],
)
def test_suggestion_for_brazilian_tickers(ticker: str, expected: AssetClass) -> None:
    assert suggest_asset_class(ticker, Currency.BRL) is expected


@pytest.mark.parametrize(
    ("ticker", "expected"),
    [
        ("AAPL", AssetClass.STOCKS),
        ("MSFT", AssetClass.STOCKS),
        ("VOO", AssetClass.ETFS_EXTERIOR),
        ("VNQ", AssetClass.ETFS_EXTERIOR),
        ("QQQ", AssetClass.ETFS_EXTERIOR),
        ("O", AssetClass.REITS),
        ("EQIX", AssetClass.REITS),
        ("SGOV", AssetClass.ETFS_EXTERIOR),
        ("TSLA", AssetClass.STOCKS),
        ("HST", AssetClass.REITS),
    ],
)
def test_suggestion_for_foreign_tickers(ticker: str, expected: AssetClass) -> None:
    assert suggest_asset_class(ticker, Currency.USD) is expected


def test_suggestion_ignores_case_and_spaces() -> None:
    assert suggest_asset_class(" bova11 ", Currency.BRL) is AssetClass.ETFS


def test_classes_are_split_by_currency() -> None:
    assert AssetClass.FIIS in classes_for(Currency.BRL)
    assert AssetClass.STOCKS not in classes_for(Currency.BRL)
    assert AssetClass.REITS in classes_for(Currency.USD)
    assert AssetClass.OUTROS in classes_for(Currency.BRL)
    assert AssetClass.OUTROS in classes_for(Currency.USD)


def test_class_must_match_the_asset_currency() -> None:
    require_class_for_currency(AssetClass.FIIS, Currency.BRL)

    with pytest.raises(InvalidTransactionError):
        require_class_for_currency(AssetClass.STOCKS, Currency.BRL)


def test_classes_without_ticker_exist_where_they_make_sense() -> None:
    for asset_class in (AssetClass.RENDA_FIXA, AssetClass.CRIPTO, AssetClass.CAIXA):
        assert asset_class in classes_for(Currency.BRL)
        assert asset_class in classes_for(Currency.USD)
    assert AssetClass.TESOURO in classes_for(Currency.BRL)
    assert AssetClass.FUNDOS in classes_for(Currency.BRL)
    assert AssetClass.TESOURO not in classes_for(Currency.USD)


def test_others_is_always_the_last_class() -> None:
    assert classes_for(Currency.BRL)[-1] is AssetClass.OUTROS
    assert classes_for(Currency.USD)[-1] is AssetClass.OUTROS


def test_unit_tickers_end_in_eleven() -> None:
    from carteira.domain.portfolio.classes import is_unit_ticker  # noqa: PLC0415

    assert is_unit_ticker("taee11")
    assert not is_unit_ticker("TAEE4")
    assert not is_unit_ticker("AAPL34")


def test_fixed_income_etfs_are_known() -> None:
    from carteira.domain.portfolio.classes import is_fixed_income_etf  # noqa: PLC0415

    assert is_fixed_income_etf("imab11")
    assert not is_fixed_income_etf("BOVA11")


@pytest.mark.parametrize("currency", [Currency.BRL, Currency.USD])
@pytest.mark.parametrize("ticker", ["BTC", "ETH", "SOL", "btc-usd", "ETH-BRL", "USDT"])
def test_crypto_is_suggested_as_cripto_in_both_currencies(ticker: str, currency: Currency) -> None:
    assert suggest_asset_class(ticker, currency) is AssetClass.CRIPTO


@pytest.mark.parametrize("ticker", ["BTCX", "BTC-EUR", "HASH11", "QBTC11", "COIN"])
def test_lookalikes_of_crypto_keep_their_usual_class(ticker: str) -> None:
    assert suggest_asset_class(ticker, Currency.USD) is not AssetClass.CRIPTO
    assert suggest_asset_class(ticker, Currency.BRL) is not AssetClass.CRIPTO
