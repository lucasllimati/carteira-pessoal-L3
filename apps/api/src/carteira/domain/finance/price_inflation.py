"""Inflação dos preços para a pessoa (ADR 0061).

- **No seu bolso:** a variação oficial de cada grupo do IPCA, com o peso dos gastos da pessoa no
  lugar do peso da família média do IBGE. Categoria sem grupo claro usa o índice geral.
- **Cesta fixa:** os mesmos produtos, sempre, pelo preço que a pessoa anota. O índice é
  encadeado: cada mês compara só os produtos que já tinham preço no mês anterior, então um
  produto novo entra sem mexer no passado. Mês sem anotação repete o último preço.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import StrEnum
from typing import Protocol

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.finance.text import normalize
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

_HUNDRED = Decimal(100)


class PriceGroup(StrEnum):
    """Os nove grupos do IPCA e o índice geral."""

    FOOD = "food"
    HOUSING = "housing"
    HOUSEHOLD = "household"
    CLOTHING = "clothing"
    TRANSPORT = "transport"
    HEALTH = "health"
    PERSONAL = "personal"
    EDUCATION = "education"
    COMMUNICATION = "communication"
    GENERAL = "general"


@dataclass(frozen=True, slots=True)
class GroupPrices:
    month_pct: Decimal
    year_pct: Decimal  # acumulado em 12 meses
    weight: Decimal  # % no orçamento da família média


@dataclass(frozen=True, slots=True)
class OfficialPrices:
    month: YearMonth
    groups: Mapping[PriceGroup, GroupPrices]


class GroupPriceProvider(Protocol):
    def latest(self) -> OfficialPrices | None: ...


# Começo de palavra no nome da categoria → grupo; com espaço no fim, a palavra inteira ("GAS "
# não pega "Gastos"). A primeira que bater vale.
_WORDS: tuple[tuple[PriceGroup, tuple[str, ...]], ...] = (
    (PriceGroup.COMMUNICATION, ("INTERNET", "TELEFON", "CELULAR", "STREAMING", "COMUNICACAO")),
    (
        PriceGroup.FOOD,
        ("ALIMENTA", "MERCADO", "FEIRA", "RESTAURANTE", "PADARIA", "DELIVERY", "LANCHE", "COMIDA"),
    ),
    (PriceGroup.CLOTHING, ("ROUPA", "VESTU", "CALCADO")),
    (PriceGroup.HOUSEHOLD, ("MOVEIS", "ELETRODOM", "UTENSILIO", "DECORACAO")),
    (
        PriceGroup.TRANSPORT,
        ("TRANSPORTE", "COMBUSTIVEL", "GASOLINA", "CARRO", "MOTO ", "VEICULO", "UBER", "ONIBUS"),
    ),
    (
        PriceGroup.HEALTH,
        ("SAUDE", "FARMACIA", "MEDIC", "DENTISTA", "CUIDADOS PESSOAIS", "HIGIENE", "BELEZA"),
    ),
    (PriceGroup.EDUCATION, ("EDUCACAO", "ESCOLA", "CURSO", "FACULDADE", "LIVRO")),
    (
        PriceGroup.PERSONAL,
        ("LAZER", "PET ", "PETS ", "ASSINATURA", "VIAGE", "ACADEMIA", "HOBB", "CULTURA"),
    ),
    (
        PriceGroup.HOUSING,
        ("MORADIA", "CASA", "ALUGUEL", "CONDOMINIO", "ENERGIA", "LUZ ", "AGUA", "GAS "),
    ),
)


def group_of(category: str | None) -> PriceGroup:
    """O grupo pelo começo de uma palavra do nome ("Contas da casa" → habitação)."""
    words = f" {normalize(category or '')} "
    for group, starts in _WORDS:
        if any(f" {start}" in words for start in starts):
            return group
    return PriceGroup.GENERAL


@dataclass(frozen=True, slots=True)
class OwnPrices:
    pct: Decimal
    shares: Mapping[PriceGroup, Decimal]  # % do gasto da pessoa em cada grupo


def own_prices(
    spent: Mapping[PriceGroup, Decimal], official: Mapping[PriceGroup, GroupPrices]
) -> OwnPrices | None:
    """`None` sem gasto ou se faltar algum grupo na resposta do IBGE."""
    positive = {group: value for group, value in spent.items() if value > 0}
    total = sum(positive.values(), Decimal(0))
    if total <= 0 or any(group not in official for group in positive):
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        shares = {group: value / total * _HUNDRED for group, value in positive.items()}
        pct = sum(
            (share * official[group].year_pct / _HUNDRED for group, share in shares.items()),
            Decimal(0),
        )
    return OwnPrices(pct, shares)


@dataclass(frozen=True, slots=True)
class BasketItem:
    name: str
    quantity: Decimal  # quanto compra por mês
    prices: Sequence[tuple[date, Decimal]]  # do mais antigo ao mais novo


@dataclass(frozen=True, slots=True)
class BasketPoint:
    month: YearMonth
    index: Decimal  # 100 no primeiro mês
    cost: Decimal  # a cesta do mês, só dos produtos já com preço


def _price_at(item: BasketItem, month: YearMonth) -> Decimal | None:
    end = month.last_day()
    return next((price for day, price in reversed(item.prices) if day <= end), None)


def basket_index(items: Sequence[BasketItem], until: YearMonth) -> list[BasketPoint]:
    """Um ponto por mês, do primeiro preço anotado até `until`."""
    days = [item.prices[0][0] for item in items if item.prices]
    if not days:
        return []
    points: list[BasketPoint] = []
    level = _HUNDRED
    before: dict[str, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for month in month_range(YearMonth.from_date(min(days)), until):
            now = {
                item.name: price * item.quantity
                for item in items
                if (price := _price_at(item, month)) is not None
            }
            base = sum(before.values(), Decimal(0))
            if base > 0:
                level *= sum((now[name] for name in before), Decimal(0)) / base
            points.append(BasketPoint(month, level, sum(now.values(), Decimal(0))))
            before = now
    return points
