"""Regras fiscais versionadas: valor, vigência e fonte legal (regra fiscal.md).

O cálculo pede a regra **vigente na data do fato gerador** (`in_force(regra, dia)`),
nunca a "atual". Mudou a lei: acrescente uma versão nova com `valid_from`, feche a
anterior com `valid_to` e cite a fonte; nunca altere uma versão já usada.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.domain.errors import DomainError


class NoRuleInForceError(DomainError):
    """Não há regra cadastrada para a data: o app não inventa alíquota nem limite."""


@dataclass(frozen=True, slots=True)
class LegalSource:
    citation: str  # "Lei 11.033/2004, art. 3º, I"
    url: str


@dataclass(frozen=True, slots=True)
class Versioned[T]:
    value: T
    valid_from: date
    valid_to: date | None  # inclusive; None = em vigor
    sources: tuple[LegalSource, ...]

    def covers(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)


def in_force[T](versions: Sequence[Versioned[T]], day: date) -> T:
    """Valor da versão vigente em `day`; sem versão, `NoRuleInForceError`."""
    for version in versions:
        if version.covers(day):
            return version.value
    raise NoRuleInForceError(f"Sem regra fiscal cadastrada para {day.isoformat()}.")


class TaxPool(StrEnum):
    """Grupos em que o prejuízo se compensa (cada um com a sua alíquota)."""

    COMMON = "comum"  # operações comuns: ações, ETF de renda variável e BDR
    FII = "fii"  # cotas de FII e Fiagro
    # Day trade (ações, ETF e BDR): o prejuízo só compensa ganho de day trade
    # (IN RFB 1.585/2015, art. 65, §§ 10 e 11; Perguntão 2026, pergunta 709).
    DAY_TRADE = "day_trade"


class SaleKind(StrEnum):
    STOCK = "acao"
    ETF = "etf"
    BDR = "bdr"
    FII = "fii"
    # Direito de subscrição (de ações ou de cotas de FII) vendido em bolsa: 15% sobre o
    # ganho, fora das isenções (Solução de Consulta Cosit 166/2021; caso direitos-001).
    RIGHTS = "direito"


POOL_OF: dict[SaleKind, TaxPool] = {
    SaleKind.STOCK: TaxPool.COMMON,
    SaleKind.ETF: TaxPool.COMMON,
    SaleKind.BDR: TaxPool.COMMON,
    SaleKind.FII: TaxPool.FII,
    SaleKind.RIGHTS: TaxPool.COMMON,
}


# Fontes (links oficiais).
_LEI_11033 = "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm"
_LEI_8668 = "https://www.planalto.gov.br/ccivil_03/leis/l8668.htm"
_LEI_9779 = "https://www.planalto.gov.br/ccivil_03/leis/l9779.htm"
_LEI_9430 = "https://www.planalto.gov.br/ccivil_03/leis/l9430.htm"
_IN_1585 = "https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494"
_PERGUNTAO_2026 = (
    "https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/"
    "perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf"
)

# Lei 11.033/2004 em vigor desde 1º/1/2005 (art. 2º e 3º).
_SINCE_2005 = date(2005, 1, 1)

RATES: dict[TaxPool, tuple[Versioned[Decimal], ...]] = {
    TaxPool.COMMON: (
        Versioned(
            Decimal("0.15"),
            _SINCE_2005,
            None,
            (
                LegalSource("Lei 11.033/2004, art. 2º, II", _LEI_11033),
                LegalSource("IN RFB 1.585/2015, arts. 56 e 57", _IN_1585),
            ),
        ),
    ),
    # FII: 20% desde a Lei 9.779/1999 (redação do art. 18); Fiagro: art. 20-D.
    TaxPool.FII: (
        Versioned(
            Decimal("0.20"),
            date(1999, 1, 20),
            None,
            (
                LegalSource("Lei 8.668/1993, arts. 18 e 20-D", _LEI_8668),
                LegalSource("Lei 9.779/1999 (redação do art. 18)", _LEI_9779),
                LegalSource("IN RFB 1.585/2015, art. 37", _IN_1585),
            ),
        ),
    ),
    TaxPool.DAY_TRADE: (
        Versioned(
            Decimal("0.20"),
            _SINCE_2005,
            None,
            (
                LegalSource("Lei 11.033/2004, art. 2º, I", _LEI_11033),
                LegalSource("IN RFB 1.585/2015, art. 65, §§ 10 e 11", _IN_1585),
                LegalSource("Perguntas e Respostas IRPF 2026, pergunta 706", _PERGUNTAO_2026),
            ),
        ),
    ),
}

# Venda de direitos de subscrição: 15% no grupo das operações comuns, sem a isenção das
# ações nem a dos FIIs (a ementa cita os arts. 56 a 59 da IN 1.585/2015). O texto completo
# no portal da Receita só abre com JavaScript; a busca oficial leva até ele.
_SC_COSIT_166 = (
    "https://normas.receita.fazenda.gov.br/sijut2consulta/consulta.action"
    "?termoBusca=Solu%C3%A7%C3%A3o+de+Consulta+Cosit+166+2021"
)
RIGHTS_SALE_POOL: tuple[Versioned[TaxPool], ...] = (
    Versioned(
        TaxPool.COMMON,
        _SINCE_2005,
        None,
        (
            LegalSource("Solução de Consulta Cosit nº 166/2021 (DOU de 29/09/2021)", _SC_COSIT_166),
            LegalSource("IN RFB 1.585/2015, arts. 56 a 59", _IN_1585),
        ),
    ),
)

# Isenção do ganho de ações (só ações) quando as alienações do mês somam até o limite.
STOCK_EXEMPTION_LIMIT: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("20000.00"),
        _SINCE_2005,
        None,
        (
            LegalSource("Lei 11.033/2004, art. 3º, I", _LEI_11033),
            LegalSource("IN RFB 1.585/2015, art. 59", _IN_1585),
        ),
    ),
)

# IRRF ("dedo-duro") sobre o valor das alienações nas operações comuns.
WITHHOLDING_RATE: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("0.00005"),
        _SINCE_2005,
        None,
        (
            LegalSource("Lei 11.033/2004, art. 2º, § 1º, IV", _LEI_11033),
            LegalSource("IN RFB 1.585/2015, art. 63", _IN_1585),
        ),
    ),
)

# IRRF de 1% sobre o resultado positivo do day trade no dia (perdas do mesmo dia
# compensam; sem dispensa por valor mínimo). Abate o imposto do mês e, se sobrar, o dos
# meses seguintes até dezembro (IN RFB 1.585/2015, art. 65, caput e §§ 1º, 4º, 8º e 9º;
# Perguntão 2026, perguntas 712, 714 e 715).
# A Lei 9.959/2000 é anterior, mas o app só tem regras a partir de 2005.
_LEI_9959 = "https://www.planalto.gov.br/ccivil_03/leis/l9959.htm"
DAY_TRADE_WITHHOLDING_RATE: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("0.01"),
        _SINCE_2005,
        None,
        (
            LegalSource("Lei 9.959/2000, art. 8º", _LEI_9959),
            LegalSource("IN RFB 1.585/2015, art. 65, caput e §§ 1º, 4º, 8º e 9º", _IN_1585),
            LegalSource(
                "Perguntas e Respostas IRPF 2026, perguntas 712, 714 e 715", _PERGUNTAO_2026
            ),
        ),
    ),
)

# Retenção de valor igual ou menor que este fica dispensada (soma do mês).
WITHHOLDING_WAIVER: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("1.00"),
        _SINCE_2005,
        None,
        (LegalSource("Lei 11.033/2004, art. 2º, §§ 4º e 5º", _LEI_11033),),
    ),
)

# DARF abaixo do mínimo não é pago: soma-se ao dos meses seguintes.
DARF_MINIMUM: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("10.00"),
        date(1997, 1, 1),
        None,
        (LegalSource("Lei 9.430/1996, art. 68, § 1º", _LEI_9430),),
    ),
)

# Código de receita do DARF de ganhos líquidos em bolsa (pessoa física). A fonte
# conferida é a atual (Perguntão 2026); o código é o mesmo da Agenda Tributária.
DARF_CODE: tuple[Versioned[str], ...] = (
    Versioned(
        "6015",
        _SINCE_2005,
        None,
        (LegalSource("Perguntas e Respostas IRPF 2026, pergunta 730", _PERGUNTAO_2026),),
    ),
)


def sources_in_force(day: date) -> list[LegalSource]:
    """Fontes das regras da apuração mensal vigentes em `day`, sem repetir, em ordem."""
    groups: list[Sequence[Versioned[object]]] = [
        *RATES.values(),
        STOCK_EXEMPTION_LIMIT,
        RIGHTS_SALE_POOL,
        WITHHOLDING_RATE,
        DAY_TRADE_WITHHOLDING_RATE,
        WITHHOLDING_WAIVER,
        DARF_MINIMUM,
        DARF_CODE,
    ]
    seen: list[LegalSource] = []
    for versions in groups:
        for version in versions:
            if version.covers(day):
                seen.extend(src for src in version.sources if src not in seen)
    return seen


def monthly_rules_cover(day: date) -> bool:
    """Há regra cadastrada para a apuração mensal nesta data? (Antes de 2005, não.)"""
    groups: list[Sequence[Versioned[object]]] = [
        *RATES.values(),
        STOCK_EXEMPTION_LIMIT,
        WITHHOLDING_RATE,
        DAY_TRADE_WITHHOLDING_RATE,
        WITHHOLDING_WAIVER,
        DARF_MINIMUM,
        DARF_CODE,
    ]
    return all(any(version.covers(day) for version in versions) for versions in groups)


# IRRF sobre juros sobre capital próprio (JCP) pago a pessoa física: tributação exclusiva
# na fonte, na data do pagamento ou do crédito (Perguntão 2026, pergunta 320).
_LEI_9249 = "https://www.planalto.gov.br/ccivil_03/leis/l9249.htm"
_LC_224 = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp224.htm"
JCP_WITHHOLDING: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("0.15"),
        date(1996, 1, 1),
        date(2025, 12, 31),
        (LegalSource("Lei 9.249/1995, art. 9º, § 2º (redação original)", _LEI_9249),),
    ),
    Versioned(
        Decimal("0.175"),
        date(2026, 1, 1),
        None,
        (
            LegalSource("Lei 9.249/1995, art. 9º, § 2º, na redação da LC 224/2025", _LEI_9249),
            LegalSource("Lei Complementar 224/2025 (efeitos desde 1º/1/2026)", _LC_224),
        ),
    ),
)

# Imposto retido nos EUA sobre dividendos pagos a estrangeiro não residente: 30%, retidos por
# quem paga (Internal Revenue Code de 1986, §§ 871(a)(1)(A) e 1441(a)). O Brasil não está na
# lista de países com tratado (IRS, conferida em 24/12/2026), então não há alíquota menor.
# Serve só para **estimar** o recebido; o imposto daqui usa o retido que a pessoa informa.
US_DIVIDEND_WITHHOLDING: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("0.30"),
        date(1987, 1, 1),
        None,
        (
            LegalSource(
                "26 U.S.C. § 871(a)(1)(A)", "https://www.law.cornell.edu/uscode/text/26/871"
            ),
            LegalSource("26 U.S.C. § 1441(a)", "https://www.law.cornell.edu/uscode/text/26/1441"),
            LegalSource(
                "IRS, United States income tax treaties A to Z",
                "https://www.irs.gov/businesses/international-businesses/"
                "united-states-income-tax-treaties-a-to-z",
            ),
        ),
    ),
)
