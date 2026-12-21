"""Aluguel (empréstimo) de ações a partir das notas: o que segue emprestado e quanto
rendeu em cada ano.

Só reapresenta o que as notas dizem. Não é apuração de imposto: o imposto da remuneração
é retido na fonte e definitivo; `year_total` só leva o líquido do ano para o IRPF.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class LendingRecord:
    """Uma liquidação de um contrato, como a nota a mostra. Valores com o sinal impresso."""

    ref: str  # identifica o contrato sem guardar o número dele
    lender: bool  # doador (quem empresta); falso = tomador
    ticker: str
    due_on: date
    settled_on: date
    rate: Decimal  # "Taxa" da nota, em %
    open: int  # "Qtd. Atual": o que segue emprestado depois desta liquidação
    gross: Decimal  # "Remuneração"
    withheld: Decimal  # "I.R.R.F"
    net: Decimal  # "Valor líquido" do contrato


@dataclass(frozen=True, slots=True)
class YearTotal:
    year: int
    count: int
    gross: Decimal
    withheld: Decimal  # sempre positivo
    net: Decimal


def open_contracts(records: Sequence[LendingRecord]) -> list[LendingRecord]:
    """Por contrato, a liquidação mais recente (no mesmo dia, a de menor sobra); só os
    que ainda têm quantidade emprestada, do vencimento mais próximo ao mais distante."""
    latest: dict[str, LendingRecord] = {}
    for record in records:
        seen = latest.get(record.ref)
        if seen is None or (record.settled_on, -record.open) > (seen.settled_on, -seen.open):
            latest[record.ref] = record
    return sorted(
        (r for r in latest.values() if r.open > 0), key=lambda r: (r.due_on, r.ticker, r.ref)
    )


def yearly_totals(records: Sequence[LendingRecord]) -> list[YearTotal]:
    """Rendimento de quem emprestou, pelo ano da liquidação, do mais novo ao mais antigo."""
    found: dict[int, tuple[int, Decimal, Decimal, Decimal]] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for record in records:
            if not record.lender:
                continue
            year = record.settled_on.year
            count, gross, withheld, net = found.get(year, (0, _ZERO, _ZERO, _ZERO))
            found[year] = (
                count + 1,
                gross + record.gross,
                withheld + abs(record.withheld),
                net + record.net,
            )
    return [YearTotal(year, *found[year]) for year in sorted(found, reverse=True)]


def year_total(records: Sequence[LendingRecord], year: int) -> YearTotal | None:
    """Remuneração de quem emprestou, liquidada em `year`, para o IRPF (dúvida 23, caso
    aluguel-001). Nada liquidado no ano = None.

    Fontes: até 31/12/2025, Lei 13.043/2014, art. 6º (regras e alíquotas de renda fixa,
    retenção pela câmara de liquidação); desde 01/01/2026, Lei 15.265/2025, art. 19 (o
    imposto retido é definitivo para a pessoa física residente, § 4º, I). A ficha vem da B3,
    que retém: "Rendimentos Sujeitos à Tributação Exclusiva/Definitiva", com o líquido, como
    aplicação financeira. O líquido é o "Valor líquido" da nota (já sem IRRF e taxas). Quem
    tomou emprestado paga a remuneração e fica de fora.
    """
    return next((total for total in yearly_totals(records) if total.year == year), None)
