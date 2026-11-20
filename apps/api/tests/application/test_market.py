"""Indicadores do mercado (sem rede): lista fixa do servidor e provedor falso."""

from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal

from carteira.application.market import IndicatorKind, market_indicators
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

AS_OF = datetime(2026, 11, 19, 20, 5, tzinfo=UTC)

ALL_SYMBOLS = {
    "BRL=X": Currency.BRL,
    "EURBRL=X": Currency.BRL,
    "^BVSP": Currency.BRL,
    "^GSPC": Currency.USD,
    "^DJI": Currency.USD,
    "^IXIC": Currency.USD,
    "BZ=F": Currency.USD,
    "GC=F": Currency.USD,
    "BTC-USD": Currency.USD,
}


def quote(symbol: str, price: str, currency: Currency, change: str | None = None) -> Quote:
    return Quote(
        ticker=symbol,
        price=Money(Decimal(price), currency),
        day_change_pct=None if change is None else Decimal(change),
        as_of=AS_OF,
    )


class FakeMarket:
    def __init__(self, quotes: dict[str, Quote]) -> None:
        self.quotes = quotes
        self.requested: dict[str, Currency] = {}

    def get_symbols(self, symbols: Mapping[str, Currency]) -> dict[str, Quote]:
        self.requested = dict(symbols)
        return {symbol: q for symbol, q in self.quotes.items() if symbol in symbols}


def test_indicators_come_in_a_fixed_order_with_labels_and_only_server_symbols() -> None:
    fake = FakeMarket({})

    values = market_indicators(fake)

    assert [(v.indicator.key, v.indicator.label) for v in values] == [
        ("usd_brl", "Dólar"),
        ("eur_brl", "Euro"),
        ("ibovespa", "Ibovespa"),
        ("sp500", "S&P 500"),
        ("dow", "Dow Jones"),
        ("nasdaq", "Nasdaq"),
        ("brent", "Petróleo Brent"),
        ("gold", "Ouro"),
        ("bitcoin", "Bitcoin"),
    ]
    assert [(v.indicator.kind, v.indicator.unit) for v in values][:3] == [
        (IndicatorKind.CURRENCY, "R$"),
        (IndicatorKind.CURRENCY, "R$"),
        (IndicatorKind.INDEX, "pts"),
    ]
    assert fake.requested == ALL_SYMBOLS


def test_currencies_keep_four_places_and_the_others_two() -> None:
    fake = FakeMarket(
        {
            "BRL=X": quote("BRL=X", "5.43215", Currency.BRL, change="-0.355"),
            "^BVSP": quote("^BVSP", "128765.435", Currency.BRL, change="0.737"),
            "BTC-USD": quote("BTC-USD", "98765.125", Currency.USD, change="2.5"),
        }
    )

    values = {v.indicator.key: v for v in market_indicators(fake)}

    assert (values["usd_brl"].value, values["usd_brl"].day_change_pct) == (
        Decimal("5.4322"),
        Decimal("-0.36"),
    )
    assert (values["ibovespa"].value, values["ibovespa"].day_change_pct) == (
        Decimal("128765.44"),
        Decimal("0.74"),
    )
    assert (values["bitcoin"].value, values["bitcoin"].day_change_pct) == (
        Decimal("98765.12"),
        Decimal("2.50"),
    )
    assert values["usd_brl"].as_of == AS_OF


def test_indicator_without_quote_has_no_values() -> None:
    fake = FakeMarket({"^GSPC": quote("^GSPC", "6000.5", Currency.USD)})

    values = {v.indicator.key: v for v in market_indicators(fake)}

    assert (values["dow"].value, values["dow"].day_change_pct, values["dow"].as_of) == (
        None,
        None,
        None,
    )
    assert values["sp500"].value == Decimal("6000.50")
    assert values["sp500"].day_change_pct is None


def test_quote_in_another_currency_is_ignored() -> None:
    fake = FakeMarket({"^GSPC": quote("^GSPC", "6000.5", Currency.BRL)})

    values = {v.indicator.key: v for v in market_indicators(fake)}

    assert values["sp500"].value is None
