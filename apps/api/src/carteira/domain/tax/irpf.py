"""Declaração anual (IRPF): códigos de Bens e Direitos e de rendimentos, e a descrição.

Códigos da tabela do programa IRPF 2026 (ano-calendário 2025), na Ajuda do programa e
no Perguntão 2026. Bens de bolsa vão pelo **custo de aquisição** (Lei 9.250/1995,
art. 25, § 2º), nunca pelo valor de mercado; o que foi comprado e vendido no mesmo ano
também vai, com as situações zeradas e as datas e valores na discriminação (art. 25,
caput). Anos seguintes usam a última tabela conferida, **sempre com aviso**
(`codes_confirmed`); anos anteriores (tabelas antigas não conferidas) ficam sem código.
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
# ETF de renda fixa (Lei 13.043/2014, art. 2º): código próprio no grupo 07.
FIXED_INCOME_ETF = _code("07", "08", "Fundos de Índice de Renda Fixa (ETF), Lei 13.043/2014")

_NOUN: dict[AssetClass, tuple[str, str]] = {
    AssetClass.ACOES: ("ação", "ações"),
    AssetClass.BDRS: ("BDR", "BDRs"),
    AssetClass.FIIS: ("cota", "cotas"),
    AssetClass.ETFS: ("cota", "cotas"),
    AssetClass.STOCKS: ("ação", "ações"),
    AssetClass.REITS: ("ação", "ações"),
    AssetClass.ETFS_EXTERIOR: ("cota", "cotas"),
}


def declaration_code(
    versions: tuple[Versioned[DeclarationCode], ...], year: int
) -> DeclarationCode | None:
    """Código do ano; sem tabela conferida para o ano, nenhum (nunca um palpite)."""
    try:
        return in_force(versions, date(year, 12, 31))
    except NoRuleInForceError:
        return None


def code_for(
    asset_class: AssetClass, year: int, *, fixed_income_etf: bool = False
) -> DeclarationCode | None:
    if fixed_income_etf and asset_class is AssetClass.ETFS:
        return declaration_code(FIXED_INCOME_ETF, year)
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


def _average(value: Decimal) -> str:
    """Custo médio com 2 a 4 casas: 10.005 → "10,005"; 10.15 → "10,15"."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        four = value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_EVEN)
    whole, fraction = f"{abs(four):.4f}".split(".")
    fraction = fraction.rstrip("0").ljust(2, "0")
    grouped = f"{int(whole):,}".replace(",", ".")
    return f"{'-' if four < 0 else ''}{grouped},{fraction}"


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
        f"{_quantity(quantity)} {noun} {ticker}, custo médio de R$ {_average(average)} "
        f"(custo total de R$ {_brl(total_cost)}), em 31/12/{year}."
    )


# Só operações em dólar entram no exterior (caso exterior-002): o país é um só.
FOREIGN_COUNTRY = "Estados Unidos"


def foreign_description(  # noqa: PLR0917 - os campos da discriminação
    asset_class: AssetClass,
    ticker: str,
    quantity: Decimal,
    cost_usd: Decimal,
    cost_brl: Decimal,
    year: int,
) -> str:
    """Discriminação de um bem do exterior em 31/12 (dúvida 10, decisão do dono em
    18/12/2026): custo em dólar e em reais, com o país e a regra da conversão."""
    if quantity <= 0:
        return f"{ticker}: posição vendida até 31/12/{year}."
    singular, plural = _NOUN.get(asset_class, ("unidade", "unidades"))
    noun, traded = (singular, "negociada") if quantity == 1 else (plural, "negociadas")
    return (
        f"{_quantity(quantity)} {noun} {ticker}, {traded} nos {FOREIGN_COUNTRY}, custo total de "
        f"US$ {_brl(cost_usd)} (R$ {_brl(cost_brl)}, cada compra convertida pela PTAX de "
        f"venda do dia), em 31/12/{year}."
    )


def same_year_description(
    asset_class: AssetClass,
    ticker: str,
    *,
    bought: tuple[Decimal, Decimal],
    sold: tuple[Decimal, Decimal],
    first: date,
    last: date,
    year: int,
) -> str:
    """Discriminação de um bem comprado e vendido no mesmo ano: quantidades, valores de
    aquisição e de alienação e as datas (Ajuda do IRPF 2026; situações em branco)."""
    _, plural = _NOUN.get(asset_class, ("unidade", "unidades"))
    bought_quantity, bought_value = bought
    sold_quantity, sold_value = sold
    sold_part = (
        "" if sold_quantity == bought_quantity else f" ({_quantity(sold_quantity)} vendidas)"
    )
    return (
        f"Adquiridas e alienadas em {year}: {_quantity(bought_quantity)} {plural} {ticker} "
        f"compradas por R$ {_brl(bought_value)} e vendidas por R$ {_brl(sold_value)}"
        f"{sold_part}, de {first:%d/%m/%Y} a {last:%d/%m/%Y}."
    )


# Perguntão IRPF 2026, pergunta 320: o JCP é tributado na data do pagamento ou do crédito,
# o que vier primeiro. Decisão do dono (18/12/2026, dúvida 18): a data de aprovação do
# anúncio público da B3 faz as vezes do crédito; sem ela, fica o pagamento (caso jcp-002).
JCP_CREDIT_SOURCE = LegalSource(
    "Perguntas e Respostas IRPF 2026, pergunta 320 (JCP no crédito ou no pagamento)",
    "https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/"
    "perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf",
)


def jcp_credit_day(pay_date: date, approved_on: date | None) -> date:
    """Dia que conta para o ano do JCP: a aprovação da B3 (o crédito), se veio antes do
    pagamento; senão, o pagamento."""
    if approved_on is not None and approved_on <= pay_date:
        return approved_on
    return pay_date
