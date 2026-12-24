"""Dados do FII nos informes que o próprio fundo entrega à CVM: valor patrimonial da cota,
cotistas e vacância.

A vacância é a área vaga dos imóveis para renda prontos, ponderada pela área de cada um. Os
números são declarados pelo fundo e a CVM não os corrige: alguns preenchem a **ocupação** no
campo da vacância (92% num fundo de shoppings cheio). Acima de `DOUBTFUL_VACANCY` o app não
afirma nada, só avisa. O corte é nosso, não é regra da CVM.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Protocol

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

DOUBTFUL_VACANCY = Decimal(50)
_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Building:
    area: Decimal
    vacancy: Decimal | None  # fração vaga, de 0 a 1


@dataclass(frozen=True, slots=True)
class Vacancy:
    reference: date  # fim do trimestre
    percent: Decimal  # 0 a 100, 2 casas
    buildings: int

    @property
    def doubtful(self) -> bool:
        return self.percent > DOUBTFUL_VACANCY


@dataclass(frozen=True, slots=True)
class FundReport:
    reference: date  # mês do informe (dia 1º)
    book_value: Decimal  # valor patrimonial por cota, em reais
    net_worth: Decimal | None
    holders: int | None
    vacancy: Vacancy | None = None


class FundReportProvider(Protocol):
    def reports(self) -> Mapping[str, FundReport]:
        """Código de 4 letras → informe mais recente; vazio quando a CVM não respondeu."""
        ...


def weighted_vacancy(reference: date, buildings: Iterable[Building]) -> Vacancy | None:
    """`None` sem imóvel pronto para renda, sem área ou com algum imóvel sem a vacância (a
    média do resto pareceria a do fundo)."""
    found = list(buildings)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        area = sum((b.area for b in found), Decimal(0))
        if not found or area <= 0:
            return None
        empty = Decimal(0)
        for building in found:
            if building.vacancy is None:
                return None
            empty += building.area * building.vacancy
        percent = (100 * empty / area).quantize(_CENT, rounding=ROUND_HALF_EVEN)
    return Vacancy(reference, percent, len(found))
