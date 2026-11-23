"""Análise de proventos com filtros: período, tipo, classe e ativo.

Tudo em Decimal, por moeda (nunca soma moedas diferentes):
- totais e **média mensal do período** (total ÷ meses do período, inclusive os meses sem
  provento), arredondada a centavos com HALF_EVEN só na saída;
- série mês a mês do período, com zero nos meses sem provento;
- agrupamentos por tipo, por classe e por ativo, com a participação no total da moeda, a
  média mensal e em quantos meses houve pagamento.

As opções dos filtros (`available_*`) listam tudo o que tem provento, em qualquer
período, para a pessoa poder trocar de filtro sem ficar presa ao resultado atual.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass

# Até 30 anos por consulta: série e agrupamentos com tamanho limitado.
MAX_MONTHS = 360
_CENT = Decimal("0.01")
_SHARE = Decimal("0.0000000001")


class InvalidPeriodError(DomainError):
    """Período vazio, invertido ou longo demais."""


@dataclass(frozen=True, slots=True)
class IncomeFilters:
    start: YearMonth
    end: YearMonth
    # Vazio = sem filtro. Tipos e classes pelos valores (`dividendo`, `fiis`...).
    kinds: frozenset[str] = field(default_factory=frozenset)
    classes: frozenset[str] = field(default_factory=frozenset)
    tickers: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True, slots=True)
class CurrencyTotal:
    total: Money
    monthly_average: Money


@dataclass(frozen=True, slots=True)
class MonthAmount:
    month: YearMonth
    currency: Currency
    amount: Money


@dataclass(frozen=True, slots=True)
class IncomeGroup:
    key: str  # tipo, classe ou ticker
    currency: Currency
    total: Money
    monthly_average: Money
    share: Decimal  # fração do total da moeda (0 a 1)
    months_paid: int


@dataclass(frozen=True, slots=True)
class IncomeAnalysis:
    start: YearMonth
    end: YearMonth
    months_count: int
    totals: dict[Currency, CurrencyTotal]
    by_month: list[MonthAmount]
    by_kind: list[IncomeGroup]
    by_class: list[IncomeGroup]
    by_ticker: list[IncomeGroup]
    available_kinds: list[str]
    available_classes: list[str]
    available_tickers: list[str]


def default_period(today: date) -> tuple[YearMonth, YearMonth]:
    """Os últimos 12 meses, incluindo o atual."""
    end = YearMonth.from_date(today)
    return end.shift(-11), end


def _average(total: Decimal, months: int) -> Decimal:
    return (total / months).quantize(_CENT, rounding=ROUND_HALF_EVEN)


def _class_of(event: IncomeEvent, classes: Mapping[str, AssetClass]) -> str:
    found = classes.get(event.ticker)
    return found.value if found is not None else AssetClass.OUTROS.value


def _groups(
    events: Sequence[IncomeEvent],
    key_of: Callable[[IncomeEvent], str],
    totals: Mapping[Currency, Decimal],
    months: int,
) -> list[IncomeGroup]:
    sums: dict[tuple[str, Currency], Decimal] = defaultdict(Decimal)
    paid: dict[tuple[str, Currency], set[YearMonth]] = defaultdict(set)
    for event in events:
        key = (key_of(event), event.amount.currency)
        sums[key] += event.amount.amount
        paid[key].add(YearMonth.from_date(event.pay_date))
    groups = [
        IncomeGroup(
            key=name,
            currency=currency,
            total=Money(total, currency),
            monthly_average=Money(_average(total, months), currency),
            share=(total / totals[currency]).quantize(_SHARE) if totals[currency] else Decimal(0),
            months_paid=len(paid[(name, currency)]),
        )
        for (name, currency), total in sums.items()
    ]
    groups.sort(key=lambda g: (g.currency.value, -g.total.amount, g.key))
    return groups


def analyze_income(
    events: Iterable[IncomeEvent], classes: Mapping[str, AssetClass], filters: IncomeFilters
) -> IncomeAnalysis:
    if filters.start > filters.end:
        raise InvalidPeriodError("O início do período precisa ser antes do fim.")
    months = list(month_range(filters.start, filters.end))
    if len(months) > MAX_MONTHS:
        raise InvalidPeriodError(f"Escolha um período de até {MAX_MONTHS // 12} anos.")
    every = list(events)

    def selected(event: IncomeEvent) -> bool:
        month = YearMonth.from_date(event.pay_date)
        return (
            filters.start <= month <= filters.end
            and (not filters.kinds or event.kind.value in filters.kinds)
            and (not filters.classes or _class_of(event, classes) in filters.classes)
            and (not filters.tickers or event.ticker in filters.tickers)
        )

    chosen = [event for event in every if selected(event)]
    totals: dict[Currency, Decimal] = defaultdict(Decimal)
    per_month: dict[tuple[YearMonth, Currency], Decimal] = defaultdict(Decimal)
    for event in chosen:
        currency = event.amount.currency
        totals[currency] += event.amount.amount
        per_month[(YearMonth.from_date(event.pay_date), currency)] += event.amount.amount
    count = len(months)
    return IncomeAnalysis(
        start=filters.start,
        end=filters.end,
        months_count=count,
        totals={
            currency: CurrencyTotal(Money(total, currency), Money(_average(total, count), currency))
            for currency, total in sorted(totals.items(), key=lambda item: item[0].value)
        },
        by_month=[
            MonthAmount(
                month, currency, Money(per_month.get((month, currency), Decimal(0)), currency)
            )
            for currency in sorted(totals, key=lambda c: c.value)
            for month in months
        ],
        by_kind=_groups(chosen, lambda e: e.kind.value, totals, count),
        by_class=_groups(chosen, lambda e: _class_of(e, classes), totals, count),
        by_ticker=_groups(chosen, lambda e: e.ticker, totals, count),
        available_kinds=sorted({e.kind.value for e in every}),
        available_classes=sorted({_class_of(e, classes) for e in every}),
        available_tickers=sorted({e.ticker for e in every}),
    )
