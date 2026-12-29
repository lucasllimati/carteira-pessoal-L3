"""Classes de ativo e a sugestão automática pelo código de negociação.

A sugestão é só um ponto de partida: a pessoa pode reclassificar qualquer ativo, e a
escolha dela (guardada fora do domínio) sempre vence. As listas de ETFs, units e
REITs conhecidos são curtas de propósito; o que não está nelas segue a regra geral.

Reais e dólares não se misturam: cada classe pertence a uma moeda (exceto renda
fixa, cripto, saldo em conta e "Outros", que existem nas duas), e as metas de alocação
são definidas por moeda. As classes sem código na bolsa (renda fixa, Tesouro, fundos,
cripto, saldo em conta) servem aos investimentos acompanhados pelo valor, mas um ativo
com código também pode usá-las (um ETF de cripto, por exemplo).
"""

import re
from enum import StrEnum

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency


class AssetClass(StrEnum):
    ACOES = "acoes"
    FIIS = "fiis"
    ETFS = "etfs"
    BDRS = "bdrs"
    STOCKS = "stocks"
    ETFS_EXTERIOR = "etfs_exterior"
    REITS = "reits"
    RENDA_FIXA = "renda_fixa"
    TESOURO = "tesouro"
    FUNDOS = "fundos"
    CRIPTO = "cripto"
    CAIXA = "caixa"  # saldo em conta
    OUTROS = "outros"


_BY_CURRENCY: dict[Currency, tuple[AssetClass, ...]] = {
    Currency.BRL: (
        AssetClass.ACOES,
        AssetClass.FIIS,
        AssetClass.ETFS,
        AssetClass.BDRS,
        AssetClass.RENDA_FIXA,
        AssetClass.TESOURO,
        AssetClass.FUNDOS,
        AssetClass.CRIPTO,
        AssetClass.CAIXA,
        AssetClass.OUTROS,
    ),
    Currency.USD: (
        AssetClass.STOCKS,
        AssetClass.ETFS_EXTERIOR,
        AssetClass.REITS,
        AssetClass.RENDA_FIXA,
        AssetClass.CRIPTO,
        AssetClass.CAIXA,
        AssetClass.OUTROS,
    ),
}

# ETFs da B3 e units (ações) que terminam em 11 e seriam confundidos com FIIs.
_BR_ETFS = frozenset(
    {
        "BOVA11", "BOVV11", "BOVB11", "BOVX11", "BRAX11", "PIBB11", "SMAL11", "SMAC11",
        "IVVB11", "SPXI11", "NASD11", "ACWI11", "WRLD11", "EURP11", "XINA11", "HASH11",
        "QBTC11", "ETHE11", "BITH11", "GOLD11", "DIVO11", "FIND11", "MATB11", "ECOO11",
        "ISUS11", "IMAB11", "IRFM11", "FIXA11", "B5P211", "DEBB11", "BBSD11", "TECK11",
    }
)  # fmt: skip
# ETFs de renda fixa da lista acima: regra de IR própria (Lei 13.043/2014).
_BR_FIXED_INCOME_ETFS = frozenset({"IMAB11", "IRFM11", "FIXA11", "B5P211", "DEBB11"})
_BR_UNITS = frozenset(
    {
        "TAEE11", "ALUP11", "SAPR11", "KLBN11", "SANB11", "BPAC11", "ENGI11", "IGTI11",
        "CPLE11", "BRBI11", "RNEW11", "AESB11",
    }
)  # fmt: skip
_US_ETFS = frozenset(
    {
        "VOO", "VTI", "IVV", "SPY", "QQQ", "QQQM", "VT", "VXUS", "VEA", "VWO", "SCHD",
        "VIG", "VYM", "VUG", "VTV", "DIA", "IWM", "BND", "AGG", "TLT", "IEF", "SHY",
        "GLD", "IAU", "XLK", "SOXX", "SMH", "JEPI", "JEPQ", "VNQ", "SCHH", "ARKK",
        # Títulos do governo e renda fixa.
        "SGOV", "BIL", "SHV", "USFR", "TFLO", "VGSH", "VGIT", "VGLT", "SCHO", "TIP",
        "LQD", "HYG", "BNDX", "VCSH", "VCIT", "JPST",
        # Índices amplos, dividendos e setores.
        "SPLG", "RSP", "ITOT", "SCHX", "SCHB", "SCHF", "SCHG", "SCHV", "IEFA", "IEMG",
        "EFA", "EEM", "VO", "VB", "VBR", "VGT", "VHT", "IJH", "IJR", "DGRO", "HDV", "DVY",
        "SPYD", "SPHD", "NOBL", "XLF", "XLE", "XLV", "XLI", "XLP", "XLU", "XLY", "XLC",
        "XLB", "XLRE", "VNQI", "SLV", "IBIT",
    }
)  # fmt: skip
_US_REITS = frozenset(
    {
        "O", "EQIX", "PLD", "AMT", "SPG", "VICI", "DLR", "PSA", "WELL", "AVB", "EQR",
        "CCI", "ARE", "STAG", "MAA", "INVH", "EXR", "WPC", "NNN", "ADC",
        "SBAC", "VTR", "ESS", "UDR", "CPT", "KIM", "REG", "FRT", "HST", "IRM", "SUI",
        "ELS", "CUBE", "MPW", "GLPI", "EPRT", "LAMR", "OHI", "BXP",
    }
)  # fmt: skip

# Final 11 é FII por padrão; estas exceções são ETFs ou units (ações).
_ELEVEN_EXCEPTIONS = {
    **dict.fromkeys(_BR_ETFS, AssetClass.ETFS),
    **dict.fromkeys(_BR_UNITS, AssetClass.ACOES),
}

# Criptomoedas mais negociadas, pelo código da moeda; aceitas também como par com o real ou
# o dólar (BTC-BRL, ETH-USD). Lista fechada: outro código segue as
# regras de sempre (HASH11 e QBTC11 são ETFs da B3; COIN é ação).
_CRYPTO = frozenset(
    {
        "BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "BNB", "USDT", "USDC", "LTC", "DOT",
        "AVAX", "LINK", "TRX", "POL", "MATIC", "BCH", "XLM", "ATOM", "UNI", "SHIB",
    }
)  # fmt: skip
_CRYPTO_QUOTES = frozenset({"BRL", "USD"})
_BR_CODE = re.compile(r"[A-Z][A-Z0-9]{3}\d{1,2}")
_BR_STOCK = re.compile(r"[A-Z0-9]{4}[345678]")
_BR_BDR = re.compile(r"[A-Z0-9]{4}3[23459]")
_BR_ELEVEN = re.compile(r"[A-Z0-9]{4}11")


def classes_for(currency: Currency) -> tuple[AssetClass, ...]:
    """Classes possíveis para ativos negociados nesta moeda, na ordem de exibição."""
    return _BY_CURRENCY[currency]


def require_class_for_currency(asset_class: AssetClass, currency: Currency) -> None:
    if asset_class not in _BY_CURRENCY[currency]:
        raise InvalidTransactionError("Classe não combina com a moeda do ativo.")


def is_fixed_income_etf(ticker: str) -> bool:
    """ETF de renda fixa conhecido (IMAB11, FIXA11...): não segue a regra dos ETFs de ações."""
    return ticker.strip().upper() in _BR_FIXED_INCOME_ETFS


def is_unit_ticker(ticker: str) -> bool:
    """Final 11 da B3. Na classe Ações é unit (certificado de depósito de ações)."""
    return _BR_ELEVEN.fullmatch(ticker.strip().upper()) is not None


def crypto_base(ticker: str) -> str | None:
    """Código da cripto conhecida, sem a moeda do par (BTC, BTC-BRL e BTC-USD = BTC);
    `None` se não é uma."""
    base, dash, quote = ticker.strip().upper().partition("-")
    if base not in _CRYPTO or (dash and quote not in _CRYPTO_QUOTES):
        return None
    return base


def quote_currency(ticker: str) -> Currency:
    """Em que moeda um código qualquer é negociado, pelo formato: quatro letras e um número
    são da B3; o resto (AAPL, VOO, BRK-B e as criptomoedas) tem preço em dólar."""
    is_brazilian = _BR_CODE.fullmatch(ticker.strip().upper()) is not None
    return Currency.BRL if is_brazilian else Currency.USD


def suggest_asset_class(ticker: str, currency: Currency) -> AssetClass:
    code = ticker.strip().upper()
    if crypto_base(code) is not None:
        return AssetClass.CRIPTO
    return _suggest_foreign(code) if currency is Currency.USD else _suggest_brazilian(code)


def _suggest_foreign(code: str) -> AssetClass:
    if code in _US_ETFS:
        return AssetClass.ETFS_EXTERIOR
    return AssetClass.REITS if code in _US_REITS else AssetClass.STOCKS


def _suggest_brazilian(code: str) -> AssetClass:
    if _BR_BDR.fullmatch(code):
        return AssetClass.BDRS
    if _BR_STOCK.fullmatch(code):
        return AssetClass.ACOES
    if _BR_ELEVEN.fullmatch(code):
        return _ELEVEN_EXCEPTIONS.get(code, AssetClass.FIIS)
    return AssetClass.OUTROS
