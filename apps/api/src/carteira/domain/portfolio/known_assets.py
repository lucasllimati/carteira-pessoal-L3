"""Cadastro de ativos conhecidos, numa lista fixa e revisável (ADR 0012): nada sai daqui.

- **ETFs da B3:** setor (no que investe), segmento (o índice), região e o CNPJ, que liga o
  código ao cadastro da CVM (gestora e administrador vêm de lá, sempre atuais). Códigos e
  CNPJs conferidos em 16/12/2026 pela denominação oficial de cada fundo.
- **ETFs no exterior:** setor, segmento e gestora. Administrador é figura do fundo
  brasileiro: não se aplica.
- **Cripto** (`crypto_base`) e **FIIs e Fiagros** (`fii_types`).

Só preenche o que está vazio. Fundo fora da lista continua a ser preenchido à mão.
"""

from dataclasses import dataclass

from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass, crypto_base
from carteira.domain.portfolio.fii_types import fii_type
from carteira.domain.portfolio.profile import Region

_CODE_LENGTH = 4
_BR = "Ações Brasil"
_US = "Ações Estados Unidos"
_WORLD = "Ações globais"
_CHINA = "Ações China"
_US_REAL_ESTATE = "Imobiliário Estados Unidos"
_FIXED = "Renda fixa"
_FOREIGN_FIXED = "Renda fixa exterior"
_CRYPTO = "Criptoativos"
_GOLD = "Ouro"


@dataclass(frozen=True, slots=True)
class KnownAsset:
    sector: str
    segment: str
    manager: str | None = None
    region: Region | None = None  # nula = a automática já está certa


# Código na B3 → (CNPJ, setor, segmento).
_BR_ETFS: dict[str, tuple[str, str, str]] = {
    "BOVA11": ("10406511000161", _BR, "Ibovespa"),
    "BOVV11": ("21407758000119", _BR, "Ibovespa"),
    "BOVB11": ("32203211000118", _BR, "Ibovespa"),
    "BOVX11": ("40155573000109", _BR, "Ibovespa"),
    "BBOV11": ("34606480000150", _BR, "Ibovespa"),
    "XBOV11": ("14120533000111", _BR, "Ibovespa"),
    "BOVS11": ("38350645000127", _BR, "Ibovespa"),
    "IBOB11": ("42427783000134", _BR, "Ibovespa"),
    "BRAX11": ("11455378000104", _BR, "IBrX-100"),
    "PIBB11": ("06323688000127", _BR, "IBrX-50"),
    "SMAL11": ("10406600000108", _BR, "Small caps"),
    "SMAC11": ("34803814000186", _BR, "Small caps"),
    "TRIG11": ("43140303000112", _BR, "Small caps"),
    "SCVB11": ("45814400000179", _BR, "Small caps"),
    "DIVO11": ("13416245000146", _BR, "Dividendos"),
    "BBSD11": ("17817528000150", _BR, "Dividendos"),
    "NDIV11": ("52116337000162", _BR, "Dividendos"),
    "NSDV11": ("52116361000100", _BR, "Dividendos"),
    "FIND11": ("11961094000181", _BR, "Financeiro"),
    "MATB11": ("13416228000109", _BR, "Materiais básicos"),
    "AGRI11": ("45081470000165", _BR, "Agronegócio"),
    "ECOO11": ("15562377000101", _BR, "Sustentabilidade"),
    "ISUS11": ("12984444000198", _BR, "Sustentabilidade"),
    "ESGB11": ("37843293000189", _BR, "Sustentabilidade"),
    "GOVE11": ("11184136000115", _BR, "Governança"),
    "SPUB11": ("57091257000113", _BR, "Estatais"),
    "BMMT11": ("48643091000100", _BR, "Momento"),
    "BREW11": ("48643130000179", _BR, "Pesos iguais"),
    "BDEF11": ("48643220000160", _BR, "Setores defensivos"),
    "HIGH11": ("55705611000127", _BR, "Alta volatilidade"),
    "GENB11": ("42134357000102", _BR, "Inovação"),
    "XFIX11": ("36046508000178", "Fundos imobiliários", "IFIX"),
    "IVVB11": ("19909560000191", _US, "S&P 500"),
    "SPXI11": ("17036289000100", _US, "S&P 500"),
    "SPXB11": ("42682199000125", _US, "S&P 500"),
    "SVAL11": ("43210375000199", _US, "Small caps"),
    "NASD11": ("35578672000163", _US, "Nasdaq-100"),
    "TECK11": ("38354844000103", _US, "Tecnologia"),
    "USTK11": ("40751130000180", _US, "Tecnologia"),
    "UTEC11": ("40952802000116", _US, "Tecnologia"),
    "HTEK11": ("41054515000151", _US, "Saúde"),
    "MILL11": ("41054489000161", _US, "Consumo digital"),
    "REVE11": ("41054432000162", _US, "Sustentabilidade"),
    "ALUG11": ("42280328000159", _US_REAL_ESTATE, "REITs"),
    "WRLD11": ("42280262000105", _WORLD, "Mundo"),
    "NUCL11": ("42280298000180", _WORLD, "Energia nuclear"),
    "XINA11": ("38542870000165", _CHINA, "China"),
    "IMAB11": ("31024153000100", _FIXED, "IMA-B (Tesouro IPCA+)"),
    "IMBB11": ("34081054000140", _FIXED, "IMA-B (Tesouro IPCA+)"),
    "B5P211": ("38354864000184", _FIXED, "IMA-B 5 (IPCA+ até 5 anos)"),
    "IB5M11": ("32880663000134", _FIXED, "IMA-B 5+ (IPCA+ longo)"),
    "B5MB11": ("34081072000122", _FIXED, "IMA-B 5+ (IPCA+ longo)"),
    "PACB11": ("44702829000101", _FIXED, "IPCA+ ultralongo"),
    "IRFM11": ("32880642000119", _FIXED, "IRF-M (prefixados)"),
    "FIXA11": ("26845780000164", _FIXED, "Prefixados"),
    "LFTS11": ("45823821000166", _FIXED, "Tesouro Selic"),
    "DEBB11": ("45064129000100", _FIXED, "Debêntures"),
    "USDB11": ("43216061000101", _FOREIGN_FIXED, "Títulos dos Estados Unidos"),
    "BNDX11": ("43216095000198", _FOREIGN_FIXED, "Títulos globais"),
    "HASH11": ("38314708000190", _CRYPTO, "Cesta de criptoativos"),
    "QBTC11": ("39979022000180", _CRYPTO, "Bitcoin"),
    "BITH11": ("41256573000168", _CRYPTO, "Bitcoin"),
    "BITI11": ("38000706000126", _CRYPTO, "Bitcoin"),
    "ETHE11": ("41907631000176", _CRYPTO, "Ethereum"),
    "QETH11": ("41706298000137", _CRYPTO, "Ethereum"),
    "SOLH11": ("56746166000106", _CRYPTO, "Solana"),
    "XRPH11": ("58430507000165", _CRYPTO, "XRP"),
    "DEFI11": ("40755515000116", _CRYPTO, "Finanças descentralizadas"),
    "WEB311": ("43951717000121", _CRYPTO, "Contratos inteligentes"),
    "GOLD11": ("37985763000149", _GOLD, _GOLD),
    "GOLB11": ("62415896000127", _GOLD, _GOLD),
    "GOLX11": ("63715020000169", _GOLD, _GOLD),
    "GLDX11": ("43210419000180", _GOLD, _GOLD),
}
# ETF em reais que leva a pessoa a outro mercado: a região automática diria "nacional".
_FOREIGN_SECTORS = frozenset({_US, _WORLD, _CHINA, _US_REAL_ESTATE, _FOREIGN_FIXED})

# Fiagros: não estão no informe mensal dos FIIs, então o CNPJ fica aqui.
_FIAGRO_CNPJS = {
    "KNCA": "41745701000137",
    "VGIA": "41081088000109",
    "SNAG": "28152777000190",
    "RZAG": "40413979000144",
    "XPCA": "41269527000101",
    "FGAA": "42405905000191",
    "RURA": "42479593000160",
    "CRAA": "48903610000121",
    "EGAF": "41224330000148",
    "GCRA": "37037297000170",
    "BBGO": "42592257000120",
    "OIAG": "41218352000103",
    "VCRA": "42502827000143",
}
# Código de 4 letras → CNPJ dos fundos que o informe mensal dos FIIs não traz.
# FI-Infra não entram no informe mensal dos FIIs, e o PMLL11 segue nele com o ISIN antigo
# (MALL). Conferidos em 01/01/2027 no cadastro da CVM e nos documentos das ofertas.
_OTHER_CNPJS = {
    "CDII": "48973783000116",
    "IFRA": "34633510000118",
    "IFRI": "53556099000179",
    "JURO": "42730834000100",
    "KDIF": "26324298000189",
    "PMLL": "26499833000132",
}
FUND_CNPJS: dict[str, str] = {
    **{ticker[:_CODE_LENGTH]: cnpj for ticker, (cnpj, _, _) in _BR_ETFS.items()},
    **_FIAGRO_CNPJS,
    **_OTHER_CNPJS,
}

_VANGUARD, _BLACKROCK, _STATE_STREET = "Vanguard", "BlackRock", "State Street"
_INVESCO, _SCHWAB, _JPM = "Invesco", "Charles Schwab", "J.P. Morgan"
_US_BONDS = "Renda fixa Estados Unidos"
# Código nos EUA → (setor, segmento, gestora).
_US_ETFS: dict[str, tuple[str, str, str]] = {
    "VOO": (_US, "S&P 500", _VANGUARD),
    "IVV": (_US, "S&P 500", _BLACKROCK),
    "SPY": (_US, "S&P 500", _STATE_STREET),
    "VTI": (_US, "Mercado total", _VANGUARD),
    "QQQ": (_US, "Nasdaq-100", _INVESCO),
    "QQQM": (_US, "Nasdaq-100", _INVESCO),
    "DIA": (_US, "Dow Jones", _STATE_STREET),
    "IWM": (_US, "Small caps", _BLACKROCK),
    "SCHD": (_US, "Dividendos", _SCHWAB),
    "VIG": (_US, "Dividendos", _VANGUARD),
    "VYM": (_US, "Dividendos", _VANGUARD),
    "VUG": (_US, "Crescimento", _VANGUARD),
    "VTV": (_US, "Valor", _VANGUARD),
    "XLK": (_US, "Tecnologia", _STATE_STREET),
    "SOXX": (_US, "Semicondutores", _BLACKROCK),
    "SMH": (_US, "Semicondutores", "VanEck"),
    "JEPI": (_US, "Renda com opções", _JPM),
    "JEPQ": (_US, "Renda com opções", _JPM),
    "ARKK": (_US, "Inovação", "ARK Invest"),
    "VT": (_WORLD, "Mundo", _VANGUARD),
    "VXUS": (_WORLD, "Mundo sem Estados Unidos", _VANGUARD),
    "VEA": (_WORLD, "Países desenvolvidos", _VANGUARD),
    "VWO": (_WORLD, "Países emergentes", _VANGUARD),
    "VNQ": (_US_REAL_ESTATE, "REITs", _VANGUARD),
    "SCHH": (_US_REAL_ESTATE, "REITs", _SCHWAB),
    "BND": (_US_BONDS, "Mercado total", _VANGUARD),
    "AGG": (_US_BONDS, "Mercado total", _BLACKROCK),
    "TLT": (_US_BONDS, "Tesouro longo", _BLACKROCK),
    "IEF": (_US_BONDS, "Tesouro de 7 a 10 anos", _BLACKROCK),
    "SHY": (_US_BONDS, "Tesouro de 1 a 3 anos", _BLACKROCK),
    "GLD": (_GOLD, _GOLD, _STATE_STREET),
    "IAU": (_GOLD, _GOLD, _BLACKROCK),
}

_COIN_NAMES = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "ADA": "Cardano",
    "DOGE": "Dogecoin", "LTC": "Litecoin", "DOT": "Polkadot", "AVAX": "Avalanche",
    "LINK": "Chainlink", "TRX": "Tron", "POL": "Polygon", "MATIC": "Polygon",
    "BCH": "Bitcoin Cash", "XLM": "Stellar", "ATOM": "Cosmos", "UNI": "Uniswap",
    "SHIB": "Shiba Inu", "USDT": "Dólar digital (USDT)", "USDC": "Dólar digital (USDC)",
}  # fmt: skip


def known_asset(ticker: str, asset_class: AssetClass, currency: Currency) -> KnownAsset | None:
    """O cadastro de um ativo da lista fixa, ou `None` se ele não está nela."""
    code = ticker.strip().upper()
    if asset_class is AssetClass.CRIPTO and (base := crypto_base(code)) is not None:
        return KnownAsset(_CRYPTO, _COIN_NAMES.get(base, base))
    if currency is Currency.USD:
        foreign = _US_ETFS.get(code)
        return KnownAsset(*foreign) if foreign else None
    etf = _BR_ETFS.get(code)
    if etf is not None:
        _, sector, segment = etf
        region = Region.INTERNACIONAL if sector in _FOREIGN_SECTORS else None
        return KnownAsset(sector, segment, region=region)
    fund = fii_type(code) if asset_class is AssetClass.FIIS else None
    return KnownAsset(fund.sector, fund.segment) if fund else None
