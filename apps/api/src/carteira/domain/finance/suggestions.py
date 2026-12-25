"""Sugestões pelo histórico (Finanças, depois da F3c): nada é gravado sem a pessoa aceitar.

- **Gastos que voltam** (assinaturas, contas, IPVA): lançamentos de saída com o mesmo
  texto sem os números que mudam (`suggest_pattern`), somados por mês, que aparecem a
  intervalos iguais de 1, 2 ou 3 meses (pelo menos 3 vezes) ou de 12 meses (pelo menos 2
  vezes), com valores até 30% diferentes entre si nas últimas vezes e ainda ativos (o
  último caiu há no máximo um intervalo). Vira uma previsão sugerida com o valor mais
  recente, ou um recorrente (o dia que costuma cair nos últimos 3 meses e a conta da
  cobrança mais recente).
  Fica de fora o que uma previsão já cobre (mesma categoria, mesmo intervalo e valor até
  30% diferente) e o que um recorrente de saída já cobre (o mesmo nome, ou a mesma regra
  da previsão).
- **Regras:** o mesmo texto em pelo menos 3 lançamentos que nenhuma regra pega. Se
  todos os escolhidos à mão foram para a mesma categoria, a regra já vem com ela; se
  nenhum foi escolhido, vem sem categoria (a pessoa escolhe); escolhas diferentes não
  viram sugestão.
"""

import itertools
import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import TOLERANCE, Planned
from carteira.domain.finance.rules import Rule, pick, strip_numbers, suggest_pattern

MIN_PATTERN = 3
MIN_REPEATS = 3
MAX_SUGGESTIONS = 20
RECENT = 3  # meses olhados para o valor e para o dia que costuma cair
_SHORT_GAPS = (1, 2, 3)
_YEAR = 12


@dataclass(frozen=True, slots=True)
class Seen:
    """Um lançamento do histórico (fora das transferências), com o texto normalizado."""

    text: str
    account_id: uuid.UUID
    month: YearMonth
    amount: Decimal  # negativo: saída
    category_id: uuid.UUID | None
    manual: bool
    day: int = 1  # dia do mês do lançamento


@dataclass(frozen=True, slots=True)
class RecurringExpense:
    pattern: str
    category_id: uuid.UUID | None  # a mais frequente no grupo
    amount: Decimal  # o do mês mais recente, positivo
    every: int
    last: YearMonth
    next: YearMonth
    count: int  # em quantos meses apareceu
    day: int  # o dia que costuma cair (mediana do primeiro lançamento dos últimos meses)
    account_id: uuid.UUID | None  # a conta da cobrança mais recente; None = não dá para lançar


@dataclass(frozen=True, slots=True)
class Fixed:
    """Um recorrente de saída que a pessoa já tem: cobre o gasto que volta."""

    pattern: str  # a descrição como `suggest_pattern` a leria
    category_id: uuid.UUID | None
    amount: Decimal  # positivo
    every: int
    end: YearMonth | None = None  # último mês do recorrente; só cobre até ele


@dataclass(frozen=True, slots=True)
class RuleSuggestion:
    pattern: str
    category_id: uuid.UUID | None
    count: int


def month_index(month: YearMonth) -> int:
    return month.year * 12 + month.month - 1


def steady_interval(months: list[YearMonth]) -> int | None:
    """O intervalo constante entre os meses (já em ordem), se houver um aceito."""
    gaps = {month_index(b) - month_index(a) for a, b in itertools.pairwise(months)}
    if len(gaps) != 1:
        return None
    [gap] = gaps
    if gap in _SHORT_GAPS and len(months) >= MIN_REPEATS:
        return gap
    if gap == _YEAR and len(months) >= 2:  # noqa: PLR2004 - duas vezes num ano já é padrão
        return gap
    return None


def _steady(amounts: list[Decimal]) -> bool:
    """As últimas vezes (até 3) com valores até 30% diferentes entre si."""
    recent = amounts[-RECENT:]
    low, high = min(recent), max(recent)
    return low > 0 and high - low <= low * TOLERANCE


def _covered(found: RecurringExpense, planned: Iterable[Planned]) -> bool:
    return any(
        p.category_id == found.category_id
        and p.rule.every == found.every
        and abs(p.amount - found.amount) <= p.amount * TOLERANCE
        for p in planned
    )


def _fixed_covers(found: RecurringExpense, fixed: Iterable[Fixed]) -> bool:
    """O mesmo nome basta (a pessoa pode ter mudado a categoria); sem nome igual, vale a
    regra da previsão (categoria, intervalo e valor até 30% diferente). Sem categoria, só
    o nome cobre. Só cobre o que ainda vale: um recorrente que termina antes do próximo mês
    esperado do gasto não o cobre."""
    return any(
        (f.end is None or f.end >= found.next)
        and (
            f.pattern == found.pattern
            or (
                f.category_id is not None
                and f.category_id == found.category_id
                and f.every == found.every
                and abs(f.amount - found.amount) <= f.amount * TOLERANCE
            )
        )
        for f in fixed
    )


@dataclass(slots=True)
class _Group:
    """Os lançamentos de um mesmo texto, resumidos por mês."""

    by_month: dict[YearMonth, Decimal] = field(default_factory=dict)
    first_day: dict[YearMonth, int] = field(default_factory=dict)
    categories: Counter[uuid.UUID] = field(default_factory=Counter)
    latest: tuple[tuple[YearMonth, int, str], uuid.UUID] | None = None

    def add(self, item: Seen) -> None:
        self.by_month[item.month] = self.by_month.get(item.month, Decimal(0)) - item.amount
        self.first_day[item.month] = min(item.day, self.first_day.get(item.month, item.day))
        if item.category_id is not None:
            self.categories[item.category_id] += 1
        key = (item.month, item.day, str(item.account_id))
        if self.latest is None or key > self.latest[0]:
            self.latest = (key, item.account_id)

    def usual_day(self) -> int:
        """A mediana (a de baixo) do primeiro lançamento de cada um dos últimos meses."""
        days = sorted(self.first_day[m] for m in sorted(self.first_day)[-RECENT:])
        return days[(len(days) - 1) // 2]


def _groups(entries: Iterable[Seen]) -> dict[str, _Group]:
    groups: dict[str, _Group] = {}
    for item in entries:
        if item.amount >= 0:
            continue
        pattern = suggest_pattern(item.text)
        if len(pattern) >= MIN_PATTERN:
            groups.setdefault(pattern, _Group()).add(item)
    return groups


def _found(pattern: str, group: _Group, today: YearMonth) -> RecurringExpense | None:
    """O gasto que volta, se o grupo tem intervalo certo, valores parecidos e segue ativo."""
    months = sorted(group.by_month)
    every = steady_interval(months)
    if every is None or month_index(today) - month_index(months[-1]) > every:
        return None
    amounts = [group.by_month[m] for m in months]
    if not _steady(amounts) or group.latest is None:
        return None
    return RecurringExpense(
        pattern=pattern,
        category_id=group.categories.most_common(1)[0][0] if group.categories else None,
        amount=amounts[-1],
        every=every,
        last=months[-1],
        next=months[-1].shift(every),
        count=len(months),
        day=group.usual_day(),
        account_id=group.latest[1],
    )


def recurring_expenses(
    entries: Iterable[Seen],
    today: YearMonth,
    planned: Sequence[Planned],
    fixed: Sequence[Fixed] = (),
) -> list[RecurringExpense]:
    """Os gastos que voltam a intervalos iguais, do maior valor para o menor."""
    found = [
        item
        for pattern, group in _groups(entries).items()
        if (item := _found(pattern, group, today)) is not None
        and not _covered(item, planned)
        and not _fixed_covers(item, fixed)
    ]
    found.sort(key=lambda f: (-f.amount, f.pattern))
    return found[:MAX_SUGGESTIONS]


def _caught(items: Sequence[Seen], rules: Sequence[Rule]) -> bool:
    """Alguma regra já pega um lançamento do grupo? Primeiro só as regras cujo texto está
    em algum texto do grupo (poucos textos distintos por grupo); `pick` roda só nelas.
    Evita testar todo lançamento contra toda regra (50 mil vezes 500 no pior caso)."""
    texts = {i.text for i in items}
    seen_texts = texts | {strip_numbers(t) for t in texts}
    candidates = [r for r in rules if r.pattern and any(r.pattern in t for t in seen_texts)]
    if not candidates:
        return False
    checked: set[tuple[str, uuid.UUID, Decimal]] = set()
    for item in items:
        key = (item.text, item.account_id, item.amount)
        if key in checked:
            continue
        checked.add(key)
        if pick(candidates, item.text, item.account_id, item.amount) is not None:
            return True
    return False


def rule_suggestions(entries: Iterable[Seen], rules: Sequence[Rule]) -> list[RuleSuggestion]:
    """Textos repetidos que nenhuma regra pega, dos mais frequentes para os menos."""
    groups: dict[str, list[Seen]] = {}
    for item in entries:
        pattern = suggest_pattern(item.text)
        if len(pattern) >= MIN_PATTERN:
            groups.setdefault(pattern, []).append(item)
    found: list[RuleSuggestion] = []
    for pattern, items in groups.items():
        if len(items) < MIN_REPEATS:
            continue
        if _caught(items, rules):
            continue
        chosen = {i.category_id for i in items if i.manual}
        if len(chosen) == 1:
            found.append(RuleSuggestion(pattern, chosen.pop(), len(items)))
        elif not chosen and all(i.category_id is None for i in items):
            found.append(RuleSuggestion(pattern, None, len(items)))
    found.sort(key=lambda s: (-s.count, s.pattern))
    return found[:MAX_SUGGESTIONS]
