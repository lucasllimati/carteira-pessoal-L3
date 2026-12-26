"""Análise de proventos com filtros: período, tipo, classe, setor e ativo.

Tudo em Decimal, por moeda (nunca soma moedas diferentes):
- totais e **média mensal do período** (total ÷ meses do período, inclusive os meses sem
  provento), em precisão cheia: arredondar (HALF_EVEN) é da borda, na API;
- série mês a mês do período, com zero nos meses sem provento;
- agrupamentos por tipo, por classe, por setor e por ativo, com a participação no total da
  moeda, a média mensal e em quantos meses houve pagamento;
- com `split`, quanto cada grupo pagou em cada mês (só os meses com provento), para o
  gráfico empilhado: a soma dos grupos de um mês é o total do mês;
- **setor** é o do cadastro do ativo; num FII, é o tipo (Tijolo, Papel...). Sem cadastro,
  vale a lista fixa de FIIs conhecidos; sem nenhum dos dois, `NO_SECTOR`;
- **média móvel de 12 meses** de cada mês do período: a soma dos 12 meses que terminam
  nele (com os mesmos filtros de tipo, classe e ativo, mesmo antes do início do período)
  dividida pelos meses desde o primeiro provento filtrado da moeda, no máximo 12. Mês
  antes do primeiro provento fica sem média (não é zero: ainda não havia o que medir).

Com `groups` (código → principal, ADR 0029), o direito ou recibo conta como o principal
em tudo (filtro, classe, setor e por ativo); "por ativo" traz em `parts` quanto cada
código do grupo pagou no período. Para ver a subscrição à parte, sem desfazer o grupo:
- `by_origin`: o período dividido em rendimento **normal** (`main`, o código principal) e de
  **subscrição** (`subscription`, os outros códigos do grupo) e `by_code`, quanto cada código
  pagou (KNRI11, KNRI12, KNRI13);
- `split` por `origin` ou `code` divide cada mês do gráfico assim;
- o filtro `codes` olha o código original (só KNRI13), antes de juntar com o principal, e
  vale junto com o filtro de ativo (que olha o principal).

As opções dos filtros (`available_*`) listam tudo o que tem provento, em qualquer
período, para a pessoa poder trocar de filtro sem ficar presa ao resultado atual.
"""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal, localcontext
from typing import Literal

from carteira.application.asset_groups import CodePart, income_parts
from carteira.domain.asset_group import grouped
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.custom_classes import ClassKey, CustomClass, base_of
from carteira.domain.portfolio.fii_types import fii_type

# Até 30 anos por consulta: série e agrupamentos com tamanho limitado.
MAX_MONTHS = 360
# Ativo sem setor no cadastro. Vazio nunca colide com um nome que a pessoa escreveu.
NO_SECTOR = ""

Split = Literal["class", "kind", "sector", "origin", "code"]
ORIGIN_MAIN = "main"
ORIGIN_SUBSCRIPTION = "subscription"


class InvalidPeriodError(DomainError):
    """Período vazio, invertido ou longo demais."""


@dataclass(frozen=True, slots=True)
class IncomeFilters:
    start: YearMonth
    end: YearMonth
    # Vazio = sem filtro. Tipos e classes pelos valores (`dividendo`, `fiis`...); a classe
    # criada pela pessoa, pelo id (ADR 0035).
    kinds: frozenset[str] = field(default_factory=frozenset)
    classes: frozenset[str] = field(default_factory=frozenset)
    tickers: frozenset[str] = field(default_factory=frozenset)
    # Nomes do cadastro; `NO_SECTOR` = os ativos sem setor.
    sectors: frozenset[str] = field(default_factory=frozenset)
    # Códigos como vieram (KNRI13), antes de juntar o recibo com o principal.
    codes: frozenset[str] = field(default_factory=frozenset)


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
class MonthGroupAmount:
    month: YearMonth
    key: str  # tipo, classe ou setor, conforme o `split`
    amount: Money


@dataclass(frozen=True, slots=True)
class IncomeGroup:
    key: str  # tipo, classe, setor ou ticker
    currency: Currency
    total: Money
    monthly_average: Money
    share: Decimal  # fração do total da moeda (0 a 1)
    months_paid: int
    parts: tuple[CodePart, ...] = ()  # só por ativo, num grupo de códigos (ADR 0029)


@dataclass(frozen=True, slots=True)
class CodeOption:
    """Um código com provento e o principal em que ele conta (o mesmo, se não é agrupado)."""

    code: str
    main: str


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
    by_sector: list[IncomeGroup] = field(default_factory=list)
    available_sectors: list[str] = field(default_factory=list)
    month_split: list[MonthGroupAmount] = field(default_factory=list)
    by_origin: list[IncomeGroup] = field(default_factory=list)  # `main` e `subscription`
    by_code: list[IncomeGroup] = field(default_factory=list)  # um por código, sem juntar
    available_codes: list[CodeOption] = field(default_factory=list)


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


def _class_of(event: IncomeEvent, classes: Mapping[str, ClassKey]) -> str:
    found = classes.get(event.ticker)
    if isinstance(found, CustomClass):
        return str(found.id)
    return found.value if found is not None else AssetClass.OUTROS.value


def resolve_sectors(
    classes: Mapping[str, ClassKey], saved: Mapping[str, str | None]
) -> dict[str, str]:
    """Setor de cada ativo: o que está no cadastro ou, num FII sem cadastro, o tipo da lista
    fixa (o que a pessoa escreveu sempre vence)."""
    result: dict[str, str] = {}
    for ticker, asset_class in classes.items():
        known = fii_type(ticker) if base_of(asset_class) is AssetClass.FIIS else None
        result[ticker] = saved.get(ticker) or (known.sector if known else NO_SECTOR)
    return result


def _month_split(
    events: Iterable[IncomeEvent], key_of: Callable[[IncomeEvent], str]
) -> list[MonthGroupAmount]:
    sums: dict[tuple[Currency, YearMonth, str], Decimal] = defaultdict(Decimal)
    for event in events:
        month = YearMonth.from_date(event.pay_date)
        sums[(event.amount.currency, month, key_of(event))] += event.amount.amount
    return [
        MonthGroupAmount(month, key, Money(total, currency))
        for (currency, month, key), total in sorted(
            sums.items(), key=lambda item: (item[0][0].value, item[0][1], item[0][2])
        )
    ]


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
    classes: Mapping[str, ClassKey],
    filters: IncomeFilters,
    today: date | None = None,
    *,
    sectors: Mapping[str, str] | None = None,
    split: Split | None = None,
    groups: Mapping[str, str] | None = None,
) -> IncomeAnalysis:
    """`today`: só o que já foi recebido (pagamento até essa data). `sectors`: de
    `resolve_sectors`."""
    if filters.start > filters.end:
        raise InvalidPeriodError("O início do período precisa ser antes do fim.")
    if _months_between(filters.start, filters.end) > MAX_MONTHS:
        raise InvalidPeriodError(f"Escolha um período de até {MAX_MONTHS // 12} anos.")
    months = list(month_range(filters.start, filters.end))
    mapping = groups or {}
    originals = [e for e in events if today is None or e.pay_date <= today]
    every = grouped(originals, mapping)

    def sector_of(event: IncomeEvent) -> str:
        return (sectors or {}).get(event.ticker, NO_SECTOR)

    key_of: dict[str, Callable[[IncomeEvent], str]] = {
        "class": lambda e: _class_of(e, classes),
        "kind": lambda e: e.kind.value,
        "sector": sector_of,
    }

    def origin_of(original: IncomeEvent) -> str:
        grouped_in = mapping.get(original.ticker, original.ticker)
        return ORIGIN_SUBSCRIPTION if grouped_in != original.ticker else ORIGIN_MAIN

    def matches(event: IncomeEvent) -> bool:
        return (
            (not filters.kinds or event.kind.value in filters.kinds)
            and (not filters.classes or _class_of(event, classes) in filters.classes)
            and (not filters.tickers or event.ticker in filters.tickers)
            and (not filters.sectors or sector_of(event) in filters.sectors)
        )

    def in_period(event: IncomeEvent) -> bool:
        return filters.start <= YearMonth.from_date(event.pay_date) <= filters.end

    # (código original, o mesmo já juntado com o principal) do que passa nos filtros.
    kept = [
        (original, event)
        for original, event in zip(originals, every, strict=True)
        if (not filters.codes or original.ticker in filters.codes) and matches(event)
    ]
    filtered = [event for _, event in kept]
    chosen = [event for _, event in kept if in_period(event)]
    picked = [original for original, event in kept if in_period(event)]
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
        by_kind=_groups(chosen, key_of["kind"], totals, count),
        by_class=_groups(chosen, key_of["class"], totals, count),
        by_sector=_groups(chosen, sector_of, totals, count),
        by_ticker=_with_parts(
            _groups(chosen, lambda e: e.ticker, totals, count), income_parts(picked, mapping)
        ),
        by_origin=_groups(picked, origin_of, totals, count),
        by_code=_groups(picked, lambda e: e.ticker, totals, count),
        available_codes=[
            CodeOption(code, main)
            for code, main in sorted(
                {(e.ticker, mapping.get(e.ticker, e.ticker)) for e in originals}
            )
        ],
        available_kinds=sorted({e.kind.value for e in every}),
        available_classes=sorted({_class_of(e, classes) for e in every}),
        available_tickers=sorted({e.ticker for e in every}),
        available_sectors=sorted({sector_of(e) for e in every}),
        rolling_average=_rolling(filtered, months),
        month_split=_split_months(split, chosen, picked, key_of, origin_of),
    )


def _split_months(
    split: Split | None,
    chosen: Sequence[IncomeEvent],
    picked: Sequence[IncomeEvent],
    key_of: Mapping[str, Callable[[IncomeEvent], str]],
    origin_of: Callable[[IncomeEvent], str],
) -> list[MonthGroupAmount]:
    """Mês a mês por classe, tipo ou setor (sobre os proventos juntados com o principal) ou
    por origem e código (sobre os códigos originais, que o grupo apagaria)."""
    if split is None:
        return []
    if split == "origin":
        return _month_split(picked, origin_of)
    if split == "code":
        return _month_split(picked, lambda e: e.ticker)
    return _month_split(chosen, key_of[split])


def _with_parts(
    groups: list[IncomeGroup], parts: Mapping[tuple[str, Currency], list[CodePart]]
) -> list[IncomeGroup]:
    return [
        replace(group, parts=tuple(parts.get((group.key, group.currency), ()))) for group in groups
    ]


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
