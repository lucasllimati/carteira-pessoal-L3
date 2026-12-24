"""Previsão de gastos (Finanças F3b, plano 2026-11-23), em reais.

- **Recorrência:** a cada N meses (1 a 60) a partir de um mês âncora, com fim opcional
  (o último mês em que ainda acontece); sem N, "só uma vez" no mês âncora. Cobre mensal
  (aluguel), a cada 2 meses (gás), anual num mês certo (IPVA, N = 12), a cada 2 anos
  (CNH, N = 24) e o gasto único.
- **Realizado x previsto:** um gasto da mesma categoria, no mês da ocorrência, com valor
  até 30% diferente do previsto realiza a ocorrência. Cada gasto realiza uma só; quando
  há mais de um candidato, o de valor mais perto vence. O resto fica "em aberto".
- **Projeção:** por mês e categoria, a soma das ocorrências previstas, das parcelas do
  cartão que ainda vêm (pelo mês da compra, como o orçamento) e dos gastos recorrentes
  (`domain.finance.recurring`).
- **Recorrente manda:** uma previsão que um gasto recorrente do mesmo mês cobre (mesma
  categoria, valor até 30% diferente, um recorrente por previsão) deixa de contar naquele
  mês: o recorrente tem dia e conta, a previsão é só um valor. Ver `cover`.
"""

import uuid
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.nearest import nearest

MAX_EVERY = 60
TOLERANCE = Decimal("0.30")


def _index(month: YearMonth) -> int:
    return month.year * 12 + month.month - 1


@dataclass(frozen=True, slots=True)
class Recurrence:
    start: YearMonth
    every: int | None  # None = só uma vez
    end: YearMonth | None = None

    def __post_init__(self) -> None:
        if self.every is not None and not 1 <= self.every <= MAX_EVERY:
            raise ValueError("every must be between 1 and 60 months")
        if self.end is not None and _index(self.end) < _index(self.start):
            raise ValueError("end before start")


def occurrences(rule: Recurrence, first: YearMonth, last: YearMonth) -> list[YearMonth]:
    """Os meses de [first, last] em que a recorrência acontece, em ordem."""
    start = _index(rule.start)
    stop = _index(last)
    if rule.end is not None:
        stop = min(stop, _index(rule.end))
    if rule.every is None:
        return [rule.start] if _index(first) <= start <= stop else []
    lower = max(start, _index(first))
    # Primeiro mês da sequência a partir de `lower` (sem percorrer os anteriores).
    step = rule.every
    begin = start + -(-(lower - start) // step) * step
    return [YearMonth(i // 12, i % 12 + 1) for i in range(begin, stop + 1, step)]


@dataclass(frozen=True, slots=True)
class Expected:
    key: uuid.UUID
    category_id: uuid.UUID
    amount: Decimal  # positivo


@dataclass(frozen=True, slots=True)
class Spending:
    key: uuid.UUID
    category_id: uuid.UUID
    amount: Decimal  # positivo: o que saiu


def match_realized(
    expected: Sequence[Expected], spent: Sequence[Spending]
) -> dict[uuid.UUID, uuid.UUID]:
    """Ocorrência → gasto que a realizou. Os pares mais próximos primeiro; cada gasto e
    cada ocorrência entram em um par só.

    Não monta todos os pares (previsões vezes gastos do mês): cada ocorrência só precisa dos
    gastos da sua categoria mais perto dela, tantos quanto as ocorrências da categoria, porque
    as outras tomam no máximo um gasto cada. O resultado é o mesmo, e o custo fica em ordenar os
    gastos (50 mil gastos parecidos contra 500 previsões deixam de ser 25 milhões de pares)."""
    groups: defaultdict[uuid.UUID, list[tuple[Decimal, int]]] = defaultdict(list)
    for j, item in enumerate(spent):
        groups[item.category_id].append((item.amount, j))
    sorted_groups = {
        category_id: ([amount for amount, _ in rows], [j for _, j in rows])
        for category_id, rows in (
            (category_id, sorted(rows)) for category_id, rows in groups.items()
        )
    }
    competing = Counter(e.category_id for e in expected)
    pairs: list[tuple[Decimal, int, int]] = []
    for i, e in enumerate(expected):
        group = sorted_groups.get(e.category_id)
        if group is None:
            continue
        amounts, indexes = group
        found = nearest(amounts, indexes, e.amount, e.amount * TOLERANCE, competing[e.category_id])
        pairs.extend((dist, i, j) for dist, j in found)
    pairs.sort()
    matched: dict[uuid.UUID, uuid.UUID] = {}
    used: set[int] = set()
    for _, i, j in pairs:
        if expected[i].key in matched or j in used:
            continue
        matched[expected[i].key] = spent[j].key
        used.add(j)
    return matched


def cover(
    expected: Sequence[Expected], recurring: Sequence[Spending]
) -> dict[uuid.UUID, uuid.UUID]:
    """Previsão → gasto recorrente que a cobre, com a mesma regra de `match_realized`
    (categoria igual, até 30% de diferença, os pares mais próximos primeiro, um para um): é o
    mesmo pareamento, só que os "gastos" são os recorrentes do mês."""
    return match_realized(expected, recurring)


@dataclass(frozen=True, slots=True)
class Planned:
    category_id: uuid.UUID
    amount: Decimal
    rule: Recurrence
    # Para o recorrente que a cobre em um mês (`covered` de `project`); sem chave, nunca é coberta.
    key: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class ProjectedMonth:
    month: YearMonth
    forecast: Decimal
    installments: Decimal
    # categoria (None = sem categoria) → (previsto, parcelas, recorrentes)
    by_category: dict[uuid.UUID | None, tuple[Decimal, Decimal, Decimal]] = field(
        default_factory=dict
    )
    recurring: Decimal = Decimal(0)


def project(
    months: Sequence[YearMonth],
    planned: Iterable[Planned],
    installments: Iterable[tuple[YearMonth, uuid.UUID | None, Decimal]],
    recurring: Iterable[tuple[YearMonth, uuid.UUID | None, Decimal]] = (),
    covered: Collection[tuple[uuid.UUID, YearMonth]] = frozenset(),
) -> list[ProjectedMonth]:
    """Previsto, parcelas e recorrentes por mês (de `months`, em ordem) e por categoria.
    `recurring` traz os gastos recorrentes (valor positivo) e `covered` os pares (chave da
    previsão, mês) que um recorrente já cobre: esses não entram no previsto."""
    cells: dict[YearMonth, dict[uuid.UUID | None, list[Decimal]]] = {m: {} for m in months}

    def add(month: YearMonth, category_id: uuid.UUID | None, column: int, amount: Decimal) -> None:
        if month in cells:
            cells[month].setdefault(category_id, [Decimal(0), Decimal(0), Decimal(0)])[column] += (
                amount
            )

    if months:
        for item in planned:
            for month in occurrences(item.rule, months[0], months[-1]):
                if item.key is None or (item.key, month) not in covered:
                    add(month, item.category_id, 0, item.amount)
    for month, category_id, amount in installments:
        add(month, category_id, 1, amount)
    for month, category_id, amount in recurring:
        add(month, category_id, 2, amount)
    return [
        ProjectedMonth(
            month,
            sum((v[0] for v in cells[month].values()), Decimal(0)),
            sum((v[1] for v in cells[month].values()), Decimal(0)),
            {c: (v[0], v[1], v[2]) for c, v in cells[month].items()},
            sum((v[2] for v in cells[month].values()), Decimal(0)),
        )
        for month in months
    ]


@dataclass(frozen=True, slots=True)
class MonthLeft:
    """O que ainda falta entrar e sair no mês em curso (nunca negativo)."""

    income: Decimal
    expense: Decimal


def left_this_month(
    *, income: Decimal, expense: Decimal, received: Decimal, spent: Decimal, pending: Decimal
) -> MonthLeft:
    """O que já entrou (`received`) e saiu (`spent`) no mês está no saldo de hoje: da receita
    média só falta o que passa disso, e do gasto, o maior entre o que falta para a média e o
    que se sabe que ainda vem (`pending`: previsões, parcelas e recorrentes em aberto)."""
    zero = Decimal(0)
    return MonthLeft(
        income=max(income - max(received, zero), zero),
        expense=max(expense - max(spent, zero), pending, zero),
    )


def project_balance(
    start: Decimal,
    *,
    left: MonthLeft,
    income: Decimal,
    expense: Decimal,
    committed: Sequence[Decimal],
) -> list[Decimal]:
    """Saldo no fim de cada mês. O primeiro é o mês em curso: o saldo de hoje e só o que
    falta (`left`). Nos seguintes, um por item de `committed`: o anterior mais a receita média
    menos o maior entre o gasto médio e o já previsto para o mês (previsões + parcelas). Um mês
    com IPVA pesa mais que a média; um mês comum não fica otimista só porque pouco foi
    previsto."""
    balances = [start + left.income - left.expense]
    for known in committed:
        balances.append(balances[-1] + income - max(expense, known))
    return balances


def first_negative(balances: Sequence[Decimal]) -> int | None:
    """O índice do primeiro mês em que o saldo fica negativo, se houver."""
    return next((i for i, value in enumerate(balances) if value < 0), None)
