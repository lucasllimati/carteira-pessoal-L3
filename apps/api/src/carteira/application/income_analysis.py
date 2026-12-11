"""Análise de proventos com filtros: período, tipo, classe e ativo.

Tudo em Decimal, por moeda (nunca soma moedas diferentes):
- totais e **média mensal do período** (total ÷ meses do período, inclusive os meses sem
  provento), em precisão cheia: arredondar (HALF_EVEN) é da borda, na API;
- série mês a mês do período, com zero nos meses sem provento;
- agrupamentos por tipo, por classe e por ativo, com a participação no total da moeda, a
  média mensal e em quantos meses houve pagamento;
- **média móvel de 12 meses** de cada mês do período: a soma dos 12 meses que terminam
  nele (com os mesmos filtros de tipo, classe e ativo, mesmo antes do início do período)
  dividida pelos meses desde o primeiro provento filtrado da moeda, no máximo 12. Mês
  antes do primeiro provento fica sem média (não é zero: ainda não havia o que medir).

As opções dos filtros (`available_*`) listam tudo o que tem provento, em qualquer
período, para a pessoa poder trocar de filtro sem ficar presa ao resultado atual.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import AssetClass

# Até 30 anos por consulta: série e agrupamentos com tamanho limitado.
MAX_MONTHS = 360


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
class RollingAverage:
    month: YearMonth
    currency: Currency
    amount: Money
    months: int  # quantos meses entraram na conta (12, ou menos no começo do histórico)


ROLLING_MONTHS = 12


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
    rolling_average: list[RollingAverage] = field(default_factory=list)


def default_period(today: date) -> tuple[YearMonth, YearMonth]:
    """Os últimos 12 meses, incluindo o atual."""
    end = YearMonth.from_date(today)
    return end.shift(-11), end


def _months_between(start: YearMonth, end: YearMonth) -> int:
    """Quantos meses de `start` a `end`, inclusive, sem montar a lista."""
    return (end.year - start.year) * 12 + end.month - start.month + 1


def _average(total: Decimal, months: int) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return total / months


def _share(part: Decimal, whole: Decimal) -> Decimal:
    if not whole:
        return Decimal(0)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return part / whole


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
            share=_share(total, totals[currency]),
            months_paid=len(paid[(name, currency)]),
        )
        for (name, currency), total in sums.items()
    ]
    groups.sort(key=lambda g: (g.currency.value, -g.total.amount, g.key))
    return groups


def analyze_income(
    events: Iterable[IncomeEvent],
    classes: Mapping[str, AssetClass],
    filters: IncomeFilters,
    today: date | None = None,
) -> IncomeAnalysis:
    """`today`: só o que já foi recebido (pagamento até essa data)."""
    if filters.start > filters.end:
        raise InvalidPeriodError("O início do período precisa ser antes do fim.")
    if _months_between(filters.start, filters.end) > MAX_MONTHS:
        raise InvalidPeriodError(f"Escolha um período de até {MAX_MONTHS // 12} anos.")
    months = list(month_range(filters.start, filters.end))
    every = [e for e in events if today is None or e.pay_date <= today]

    def matches(event: IncomeEvent) -> bool:
        return (
            (not filters.kinds or event.kind.value in filters.kinds)
            and (not filters.classes or _class_of(event, classes) in filters.classes)
            and (not filters.tickers or event.ticker in filters.tickers)
        )

    filtered = [event for event in every if matches(event)]
    chosen = [
        event
        for event in filtered
        if filters.start <= YearMonth.from_date(event.pay_date) <= filters.end
    ]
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
        rolling_average=_rolling(filtered, months),
    )


def _rolling(events: Sequence[IncomeEvent], months: Sequence[YearMonth]) -> list[RollingAverage]:
    """Média móvel de 12 meses de cada mês de `months`, por moeda (ver o docstring do
    módulo). Soma por mês uma vez e percorre só a janela de cada mês."""
    per_month: dict[Currency, dict[YearMonth, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for event in events:
        per_month[event.amount.currency][YearMonth.from_date(event.pay_date)] += event.amount.amount
    result: list[RollingAverage] = []
    for currency in sorted(per_month, key=lambda c: c.value):
        sums = per_month[currency]
        first = min(sums)
        for month in months:
            if month < first:
                continue
            count = min(ROLLING_MONTHS, _months_between(first, month))
            total = sum(
                (sums.get(month.shift(-back), Decimal(0)) for back in range(count)), Decimal(0)
            )
            result.append(
                RollingAverage(month, currency, Money(_average(total, count), currency), count)
            )
    return result
