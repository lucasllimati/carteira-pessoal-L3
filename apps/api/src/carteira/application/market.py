"""Indicadores do mercado para a visão geral: câmbio, índices, commodities e cripto.

A lista é fixa no servidor: nenhum dado da pessoa vai ao provedor, só estes símbolos.
Os valores servem só para exibição (não entram em conta nenhuma), por isso já saem
daqui arredondados (`ROUND_HALF_EVEN`): 4 casas para câmbio, 2 para o resto.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.market import MarketIndicatorProvider, Quote
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency

_CURRENCY_STEP = Decimal("0.0001")
_STEP = Decimal("0.01")


class IndicatorKind(StrEnum):
    CURRENCY = "currency"
    INDEX = "index"
    COMMODITY = "commodity"
    CRYPTO = "crypto"


@dataclass(frozen=True, slots=True)
class Indicator:
    key: str
    label: str
    symbol: str
    currency: Currency
    kind: IndicatorKind
    unit: str


@dataclass(frozen=True, slots=True)
class IndicatorValue:
    indicator: Indicator
    value: Decimal | None
    day_change_pct: Decimal | None
    as_of: datetime | None


_BRL, _USD = Currency.BRL, Currency.USD
_CUR, _IDX = IndicatorKind.CURRENCY, IndicatorKind.INDEX
_COM, _CRY = IndicatorKind.COMMODITY, IndicatorKind.CRYPTO

INDICATORS: tuple[Indicator, ...] = (
    Indicator("usd_brl", "Dólar", "BRL=X", _BRL, _CUR, "R$"),
    Indicator("eur_brl", "Euro", "EURBRL=X", _BRL, _CUR, "R$"),
    Indicator("ibovespa", "Ibovespa", "^BVSP", _BRL, _IDX, "pts"),
    Indicator("sp500", "S&P 500", "^GSPC", _USD, _IDX, "pts"),
    Indicator("dow", "Dow Jones", "^DJI", _USD, _IDX, "pts"),
    Indicator("nasdaq", "Nasdaq", "^IXIC", _USD, _IDX, "pts"),
    Indicator("brent", "Petróleo Brent", "BZ=F", _USD, _COM, "US$"),
    Indicator("gold", "Ouro", "GC=F", _USD, _COM, "US$"),
    Indicator("bitcoin", "Bitcoin", "BTC-USD", _USD, _CRY, "US$"),
)


def market_indicators(provider: MarketIndicatorProvider) -> list[IndicatorValue]:
    """Cada indicador da lista, na ordem; sem cotação (ou em outra moeda), valores `None`."""
    quotes = provider.get_symbols({item.symbol: item.currency for item in INDICATORS})
    return [_value(item, quotes.get(item.symbol)) for item in INDICATORS]


def _value(indicator: Indicator, quote: Quote | None) -> IndicatorValue:
    if quote is None or quote.price.currency is not indicator.currency:
        return IndicatorValue(indicator, value=None, day_change_pct=None, as_of=None)
    step = _CURRENCY_STEP if indicator.kind is IndicatorKind.CURRENCY else _STEP
    change = quote.day_change_pct
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return IndicatorValue(
            indicator,
            value=quote.price.amount.quantize(step, rounding=ROUND_HALF_EVEN),
            day_change_pct=None
            if change is None
            else change.quantize(_STEP, rounding=ROUND_HALF_EVEN),
            as_of=quote.as_of,
        )
