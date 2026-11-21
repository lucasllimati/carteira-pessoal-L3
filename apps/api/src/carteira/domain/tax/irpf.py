"""Declaração anual (IRPF): códigos de Bens e Direitos e de rendimentos, e a descrição.

Códigos da tabela do programa IRPF 2026 (ano-calendário 2025), na Ajuda do programa e
no Perguntão 2026. Bens de bolsa vão pelo **custo de aquisição** (Lei 9.250/1995,
art. 25, § 2º), nunca pelo valor de mercado. Para anos seguintes, enquanto a Receita
não publicar a tabela nova, vale a última versão e a tela avisa (`codes_confirmed`).
"""

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.rules import LegalSource, NoRuleInForceError, Versioned, in_force

_AJUDA_2026 = "https://downloadirpf.receita.fazenda.gov.br/irpf/2026/irpf/arquivos/IRPF2026-1.5.zip"
_LEI_9250 = "https://www.planalto.gov.br/ccivil_03/leis/l9250.htm"
AJUDA_2026 = LegalSource(
    "Ajuda do programa IRPF 2026, tabela de códigos (dentro do .zip do programa)",
    _AJUDA_2026,
)
COST_RULE = LegalSource("Lei 9.250/1995, art. 25, § 2º (valores de aquisição)", _LEI_9250)
# Anos-calendário com a tabela conferida no programa oficial (antes: tabelas antigas,
# não conferidas; depois: a última vale até a Receita publicar a nova).
CODES_CONFIRMED_FROM = 2025
CODES_CONFIRMED_THROUGH = 2025
_TABLE_SINCE = date(2025, 1, 1)


@dataclass(frozen=True, slots=True)
class DeclarationCode:
    group: str
    code: str
    label: str

    def __str__(self) -> str:
        return f"{self.group}.{self.code}"


def _code(group: str, code: str, label: str) -> tuple[Versioned[DeclarationCode], ...]:
    return (Versioned(DeclarationCode(group, code, label), _TABLE_SINCE, None, (AJUDA_2026,)),)


# Bens e Direitos dos ativos negociados por quantidade no Brasil (vêm do ledger).
ASSET_CODES: dict[AssetClass, tuple[Versioned[DeclarationCode], ...]] = {
    AssetClass.ACOES: _code("03", "01", "Ações (inclusive as listadas em bolsa)"),
    AssetClass.BDRS: _code(
        "04", "04", "Ativos negociados em bolsa no Brasil (BDRs, opções e outros)"
    ),
    AssetClass.FIIS: _code("07", "03", "Fundo de Investimento Imobiliário (FII)"),
    AssetClass.ETFS: _code("07", "06", "ETF: entidade de investimento (Lei 14.754/2023)"),
}

# Rendimentos (fichas Isentos e Exclusivos).
DIVIDENDS = _code("isentos", "09", "Lucros e dividendos recebidos")
FII_INCOME = _code("isentos", "99", "Outros (rendimentos de FII e Fiagro)")
EXEMPT_STOCK_GAINS = _code(
    "isentos", "20", "Ganhos líquidos em operações no mercado à vista de ações (até R$ 20 mil)"
)
BONUS_SHARES = _code("isentos", "18", "Incorporação de reservas ao capital (bonificações)")
JCP = _code("exclusivos", "10", "Juros sobre capital próprio")

_NOUN: dict[AssetClass, tuple[str, str]] = {
    AssetClass.ACOES: ("ação", "ações"),
    AssetClass.BDRS: ("BDR", "BDRs"),
    AssetClass.FIIS: ("cota", "cotas"),
    AssetClass.ETFS: ("cota", "cotas"),
}


def declaration_code(
    versions: tuple[Versioned[DeclarationCode], ...], year: int
) -> DeclarationCode | None:
    """Código do ano; sem tabela conferida para o ano, nenhum (nunca um palpite)."""
    try:
        return in_force(versions, date(year, 12, 31))
    except NoRuleInForceError:
        return None


def code_for(asset_class: AssetClass, year: int) -> DeclarationCode | None:
    versions = ASSET_CODES.get(asset_class)
    return None if versions is None else declaration_code(versions, year)


def codes_confirmed(year: int) -> bool:
    return CODES_CONFIRMED_FROM <= year <= CODES_CONFIRMED_THROUGH


def _brl(value: Decimal) -> str:
    """1234.5 → "1.234,50" (texto da descrição, que vai para o programa da Receita)."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        cents = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)
    whole, fraction = f"{abs(cents):.2f}".split(".")
    grouped = f"{int(whole):,}".replace(",", ".")
    return f"{'-' if cents < 0 else ''}{grouped},{fraction}"


def _quantity(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    whole, _, fraction = text.partition(".")
    grouped = f"{int(whole):,}".replace(",", ".")
    return f"{grouped},{fraction}" if fraction else grouped


def description(
    asset_class: AssetClass, ticker: str, quantity: Decimal, total_cost: Decimal, year: int
) -> str:
    """Texto da "Discriminação" de um bem de bolsa em 31/12 (sem corretora nem CNPJ)."""
    if quantity <= 0:
        return f"{ticker}: posição vendida até 31/12/{year}."
    singular, plural = _NOUN.get(asset_class, ("unidade", "unidades"))
    noun = singular if quantity == 1 else plural
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        average = total_cost / quantity
    return (
        f"{_quantity(quantity)} {noun} {ticker}, custo médio de R$ {_brl(average)} "
        f"(custo total de R$ {_brl(total_cost)}), em 31/12/{year}."
    )
