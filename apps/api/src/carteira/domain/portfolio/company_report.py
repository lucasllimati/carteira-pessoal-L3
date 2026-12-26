"""Lucro e patrimônio por ação das empresas, pelos balanços entregues à CVM.

- Lucro de 12 meses: o do último exercício, mais o acumulado deste, menos o mesmo acumulado do
  anterior. Só a parte dos sócios da empresa (sem a dos minoritários das controladas).
- A CVM não diz se a quantidade de ações está em unidades ou em milhares, e as empresas usam as
  duas. O lucro por ação que elas declaram decide (`share_scale`); sem um que confira, o app não
  mostra número nenhum.
- Todas as ações valem o mesmo na conta (ON e PN), sem as que a empresa guarda em tesouraria.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from typing import Protocol

from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_SCALES = (Decimal(1), Decimal(1000))
# O lucro por ação usa a média de ações do período: aceita uma diferença para a do fim.
_NEAR = (Decimal("0.8"), Decimal("1.25"))
# Quantas ações há em cada unit, pelo formulário cadastral das empresas na CVM. Fora da lista,
# sem número (IGTI11: a preferencial tem direito a mais que a ordinária).
SHARES_IN_UNIT: Mapping[str, int] = {
    "ALUP": 3,
    "BPAC": 3,
    "BRBI": 3,
    "ENGI": 5,
    "KLBN": 5,
    "SANB": 2,
    "SAPR": 5,
    "TAEE": 3,
}


@dataclass(frozen=True, slots=True)
class CompanyReport:
    reference: date  # fim do período do balanço
    book_value: Decimal  # patrimônio por ação, em reais (negativo quando deve mais do que tem)
    profit: Decimal | None  # lucro de 12 meses por ação; negativo no prejuízo


@dataclass(frozen=True, slots=True)
class CompanyYear:
    """Um exercício da empresa inteira, em reais. Não é por ação: desdobramento e emissão
    mudam a quantidade, e os anos deixariam de ser comparáveis."""

    year: int
    equity: Decimal  # dos sócios da empresa, sem os minoritários
    profit: Decimal  # dos sócios; negativo no prejuízo


class CompanyHistoryProvider(Protocol):
    def histories(self) -> Mapping[str, tuple[CompanyYear, ...]]:
        """Código de 4 letras → exercícios, do mais antigo ao mais novo; vazio sem a CVM."""
        ...


class CompanyReportProvider(Protocol):
    def reports(self) -> Mapping[str, CompanyReport]:
        """Código de 4 letras → balanço mais recente; vazio quando a CVM não respondeu."""
        ...


def share_scale(profit: Decimal, shares: Decimal, declared: Iterable[Decimal]) -> Decimal | None:
    """1 ou 1000: por quanto multiplicar `shares` para o lucro por ação bater com o declarado."""
    if profit == 0 or shares <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for each in declared:
            if each == 0:
                continue
            for scale in _SCALES:
                if _NEAR[0] <= profit / (shares * scale) / each <= _NEAR[1]:
                    return scale
    return None


def shares_in(ticker: str) -> int | None:
    """Quantas ações o código representa: 1 na ação, as da composição na unit; `None` quando
    não é uma das duas ou a unit não está na lista."""
    root, suffix = ticker[:4], ticker[4:]
    if suffix in {"3", "4", "5", "6", "7", "8"}:
        return 1
    return SHARES_IN_UNIT.get(root) if suffix == "11" else None
