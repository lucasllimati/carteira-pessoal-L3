"""Previdência privada: limite do PGBL e tabela regressiva (caso previdencia-001).

- PGBL: o aporte é dedutível até 12% dos rendimentos que entram na base de cálculo da
  declaração, no modelo completo e para quem também contribui para a previdência oficial
  (ou já é aposentado ou pensionista). VGBL não é dedutível.
- Tabela regressiva: a alíquota cai com o tempo de cada aporte, de 35% (até 2 anos) a 10%
  (mais de 10 anos), com imposto só na fonte. No PGBL incide sobre todo o valor recebido;
  no VGBL, só sobre o rendimento.

Só informa a faixa: o app não calcula o imposto do resgate (a ordem em que os aportes
saem é do plano).
"""

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.tax.rules import LegalSource, Versioned, in_force
from carteira.domain.tax.year_calendar import PERGUNTAO_2026

_CENT = Decimal("0.01")
_ZERO = Decimal(0)


class PensionPlan(StrEnum):
    PGBL = "pgbl"
    VGBL = "vgbl"


class PensionRegime(StrEnum):
    """Como o resgate é tributado; sem escolha ainda, fica vazio no cadastro."""

    PROGRESSIVE = "progressive"
    REGRESSIVE = "regressive"


# (último ano completo da faixa, alíquota); None = acima da última.
type YearBrackets = tuple[tuple[int | None, Decimal], ...]

DEDUCTION_LIMIT: tuple[Versioned[Decimal], ...] = (
    Versioned(
        Decimal("0.12"),
        date(2005, 1, 1),
        None,
        (
            LegalSource(
                "Lei 9.532/1997, art. 11; Perguntas e Respostas IRPF 2026, pergunta 335",
                PERGUNTAO_2026,
            ),
        ),
    ),
)

REGRESSIVE_BRACKETS: tuple[Versioned[YearBrackets], ...] = (
    Versioned(
        (
            (2, Decimal("0.35")),
            (4, Decimal("0.30")),
            (6, Decimal("0.25")),
            (8, Decimal("0.20")),
            (10, Decimal("0.15")),
            (None, Decimal("0.10")),
        ),
        date(2005, 1, 1),
        None,
        (
            LegalSource(
                "Lei 11.053/2004, art. 1º; Perguntas e Respostas IRPF 2026, pergunta 187",
                PERGUNTAO_2026,
            ),
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class DeductionRoom:
    limit: Decimal
    contributed: Decimal
    room: Decimal  # quanto ainda cabe
    excess: Decimal  # o que passou do limite e não abate


def deduction_room(taxable_income: Decimal, contributed: Decimal, day: date) -> DeductionRoom:
    """Quanto do PGBL ainda abate. O limite é truncado no centavo: nunca sugere a mais."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        limit = (taxable_income * in_force(DEDUCTION_LIMIT, day)).quantize(
            _CENT, rounding=ROUND_DOWN
        )
        return DeductionRoom(
            limit=limit,
            contributed=contributed,
            room=max(limit - contributed, _ZERO),
            excess=max(contributed - limit, _ZERO),
        )


def years_later(day: date, years: int) -> date:
    """O mesmo dia, `years` anos depois; 29/02 vira 28/02 no ano comum."""
    last = calendar.monthrange(day.year + years, day.month)[1]
    return date(day.year + years, day.month, min(day.day, last))


@dataclass(frozen=True, slots=True)
class Contribution:
    day: date
    amount: Decimal


@dataclass(frozen=True, slots=True)
class BracketTotal:
    rate: Decimal
    amount: Decimal


@dataclass(frozen=True, slots=True)
class NextDrop:
    """A próxima vez que um aporte muda de faixa."""

    day: date
    rate: Decimal
    amount: Decimal


def _place(paid: date, today: date, brackets: YearBrackets) -> tuple[Decimal, date | None]:
    """A alíquota de um aporte em `today` e o dia em que ele muda de faixa."""
    for years, rate in brackets:
        if years is None:
            return rate, None
        end = years_later(paid, years)  # "inferior ou igual a N anos"
        if today <= end:
            return rate, end + timedelta(days=1)
    raise AssertionError("a última faixa não tem fim")


def by_bracket(
    contributions: Iterable[Contribution], today: date
) -> tuple[list[BracketTotal], NextDrop | None]:
    """Os aportes somados por alíquota (da maior à menor) e a próxima queda."""
    brackets = in_force(REGRESSIVE_BRACKETS, today)
    totals: dict[Decimal, Decimal] = {}
    drops: dict[date, dict[Decimal, Decimal]] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in contributions:
            rate, changes_on = _place(item.day, today, brackets)
            totals[rate] = totals.get(rate, _ZERO) + item.amount
            if changes_on is not None:
                after, _ = _place(item.day, changes_on, brackets)
                same_day = drops.setdefault(changes_on, {})
                same_day[after] = same_day.get(after, _ZERO) + item.amount
    ordered = [BracketTotal(rate, totals[rate]) for rate in sorted(totals, reverse=True)]
    if not drops:
        return ordered, None
    day = min(drops)
    # Dois aportes de faixas diferentes no mesmo dia: vale citar a maior soma.
    rate, amount = max(drops[day].items(), key=lambda pair: pair[1])
    return ordered, NextDrop(day, rate, amount)
