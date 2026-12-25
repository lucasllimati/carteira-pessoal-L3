"""IR e IOF estimados da renda fixa no resgate (caso rf-001; ADR 0027).

Estimativa para a tela, nunca DARF: o banco retém na fonte. Regras versionadas pela data
do resgate (fato gerador); o prazo de cada aplicação conta da data do próprio aporte
(Lei 11.033/2004, art. 1º, § 1º, II, "b").

- Tabela regressiva (CDB, RDB, LC, Tesouro Direto, debêntures comuns): Lei 11.033/2004,
  art. 1º, I a IV.
- IOF no resgate antes de 30 dias, limitado a um percentual do rendimento que cai dia a
  dia: Decreto 6.306/2007, art. 32 e tabela anexa. Cobrado antes do IR, que incide sobre o
  rendimento que sobra. Só na tabela regressiva: LCA, CRA e CRI têm alíquota zero (art. 32,
  § 2º, V e VI); o IOF de LCI e LIG fica de fora: o decreto não lhes dá alíquota zero, mas
  a carência delas costuma passar de 30 dias (dúvida 31, decidida em 19/12/2026; confira no
  informe se houver resgate antes de 30 dias).
- Isentos para pessoa física: LCI, LCA, CRI, CRA e LIG emitidos **e** integralizados até
  31/12/2026, mesmo comprados depois no secundário (Lei 11.033/2004, art. 3º, II e IV; Lei
  13.097/2015, art. 90, I, para a LIG; Lei 15.588/2026, art. 38). Renovação ou repactuação
  depois de 2026 é aplicação nova e paga 5% (dúvida 31).
- Lei 15.588/2026 (art. 36 e art. 40, IV): 5% na fonte a partir de 1º/1/2027 para LCI,
  CRI, LCA, CRA e LIG. Na tributação `FLAT`, cada aplicação até 31/12/2026 segue isenta
  (art. 38) e as de 2027 em diante pagam 5%.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.tax.rules import LegalSource, Versioned, in_force

_CENT = Decimal("0.01")
_ZERO = Decimal(0)

_LEI_11033 = "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm"
_DECRETO_6306 = (
    "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2007/decreto/d6306compilado.htm"
)
_LEI_13097 = "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13097.htm"
_LEI_15588 = "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/lei/L15588.htm"


class TaxRegime(StrEnum):
    """Como o rendimento é tributado, escolhido no cadastro do investimento."""

    REGRESSIVE = "regressive"  # CDB, RDB, LC, Tesouro Direto, debêntures comuns
    EXEMPT = "exempt"  # LCI, LCA, CRI, CRA emitidos e integralizados até 31/12/2026
    FLAT = "flat"  # Lei 15.588/2026: aplicações a partir de 1º/1/2027 pagam 5%


# (último dia da faixa, alíquota); None = acima da última faixa.
type Brackets = tuple[tuple[int | None, Decimal], ...]

REGRESSIVE_BRACKETS: tuple[Versioned[Brackets], ...] = (
    Versioned(
        (
            (180, Decimal("0.225")),
            (360, Decimal("0.20")),
            (720, Decimal("0.175")),
            (None, Decimal("0.15")),
        ),
        date(2005, 1, 1),
        None,
        (LegalSource("Lei 11.033/2004, art. 1º, I a IV", _LEI_11033),),
    ),
)

# Percentual do rendimento limite do IOF do 1º ao 29º dia (do 30º em diante, zero).
_IOF_TABLE = "96 93 90 86 83 80 76 73 70 66 63 60 56 53 50 46 43 40 36 33 30 26 23 20 16 13 10 6 3"
IOF_LIMITS: tuple[Versioned[tuple[Decimal, ...]], ...] = (
    Versioned(
        tuple(Decimal(pct) / 100 for pct in _IOF_TABLE.split()),
        date(2008, 1, 1),
        None,
        (LegalSource("Decreto 6.306/2007, art. 32 e tabela anexa", _DECRETO_6306),),
    ),
)

FLAT_RATE: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("0.05"),
        date(2027, 1, 1),
        None,
        (LegalSource("Lei 15.588/2026, art. 36, art. 38 e art. 40, IV", _LEI_15588),),
    ),
)

# Art. 38: o que foi emitido e integralizado até esta data segue a regra anterior.
FLAT_TRANSITION_END = date(2026, 12, 31)

EXEMPTION_SOURCES = (
    LegalSource("Lei 11.033/2004, art. 3º, II e IV", _LEI_11033),
    LegalSource("Lei 13.097/2015, art. 90, I (LIG)", _LEI_13097),
    LegalSource("Lei 15.588/2026, art. 38 (emitidos e integralizados até 31/12/2026)", _LEI_15588),
)


@dataclass(frozen=True, slots=True)
class NetEstimate:
    """Bruto e rendimento como vieram; IOF e IR em centavos; líquido = bruto - IOF - IR."""

    gross: Decimal
    yield_: Decimal
    iof: Decimal
    income_tax: Decimal
    net: Decimal


def regressive_rate(days: int, on: date) -> Decimal:
    for last_day, rate in in_force(REGRESSIVE_BRACKETS, on):
        if last_day is None or days <= last_day:
            return rate
    raise AssertionError("a última faixa não tem fim")  # pragma: no cover


def iof_limit(days: int, on: date) -> Decimal:
    limits = in_force(IOF_LIMITS, on)
    return limits[max(days, 1) - 1] if days <= len(limits) else _ZERO


def net_estimate(
    gross: Decimal, lots: Sequence[tuple[date, Decimal]], regime: TaxRegime, on: date
) -> NetEstimate:
    """Líquido estimado se tudo fosse resgatado em `on`.

    O rendimento (bruto menos o custo dos lotes) é rateado entre os lotes pelo custo, e
    cada parte paga pelo prazo do seu lote. Sem rendimento, nada de imposto. Regra sem
    vigência na data (ex.: 5% antes de 2027) levanta `NoRuleInForceError`.
    """
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        cost = sum((amount for _, amount in lots), _ZERO)
        earned = gross - cost
        iof = tax = _ZERO
        if earned > 0 and cost > 0 and regime is not TaxRegime.EXEMPT:
            for start, amount in lots:
                part = earned * amount / cost
                days = (on - start).days
                if regime is TaxRegime.FLAT:
                    # Aplicação até 31/12/2026 segue isenta (art. 38); depois, 5%.
                    if start > FLAT_TRANSITION_END:
                        tax += part * in_force(FLAT_RATE, on)
                    continue
                lot_iof = part * iof_limit(days, on)
                iof += lot_iof
                tax += (part - lot_iof) * regressive_rate(days, on)
        iof = iof.quantize(_CENT, ROUND_HALF_EVEN)
        tax = tax.quantize(_CENT, ROUND_HALF_EVEN)
        return NetEstimate(
            gross=gross,
            yield_=earned,
            iof=iof,
            income_tax=tax,
            net=gross - iof - tax,
        )


def gross_yield_for_net(net_yield: Decimal, days: int, on: date) -> Decimal:
    """Rendimento bruto que a tabela regressiva deixaria em `net_yield` (caso rf-002).

    É a conta de `net_estimate` ao contrário, para uma aplicação só, sem arredondar."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        kept = (1 - iof_limit(days, on)) * (1 - regressive_rate(days, on))
        return net_yield / kept
