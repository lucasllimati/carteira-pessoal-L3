"""Lançamentos recorrentes de Finanças (AUVP): o modelo que se repete e o que cada mês pede.

- **Agenda:** a cada N meses (1 a 60) a partir de um mês, num dia do mês (1 a 31; em mês
  mais curto vale o último dia), com fim opcional (o último mês em que ainda acontece).
  Mensal (aluguel, salário), a cada 2 meses (gás), anual (N = 12) e assim por diante.
  Reaproveita a conta de meses da previsão de gastos (`forecast.occurrences`).
- **Já veio no extrato:** um lançamento do mês, na mesma conta e no mesmo sentido, mostra que a
  ocorrência já está nos lançamentos (o extrato do banco chegou antes). Vale em três casos:
  o mesmo nome e valor até 10% diferente, em qualquer dia do mês; o mesmo nome, a até 7 dias
  do previsto e valor até 50% diferente (a conta de luz que subiu); ou, sem o nome, a até 7
  dias e valor até 10% diferente. Só o valor não basta: uma compra parecida no fim do mês
  passaria por aluguel. Cada lançamento realiza uma só ocorrência; quem tem o nome vem antes e,
  depois, o valor mais perto.
- **Já lançado pelo recorrente:** o caminho de volta. Uma linha nova do extrato, na mesma
  conta e no mesmo sentido, até 10% diferente e a até 7 dias de um lançamento que um
  recorrente criou, é esse lançamento: importá-la o deixaria em dobro (`match_posted`).
- **Valor sugerido:** conta de valor que muda (luz, água): ao lançar por "outro valor", a
  média dos últimos lançamentos que o próprio modelo criou, no mesmo sentido dele
  (`suggest_amount`). Sem histórico, ou com a média igual ao valor do modelo, não há sugestão.
"""

import calendar
import heapq
import re
import uuid
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from typing import NamedTuple

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.forecast import Recurrence, occurrences
from carteira.domain.finance.guess import GENERIC_WORDS
from carteira.domain.finance.nearest import nearest
from carteira.domain.finance.text import normalize

MAX_DAY = 31
ARRIVED_TOLERANCE = Decimal("0.10")
NAMED_TOLERANCE = Decimal("0.50")  # com o mesmo nome e perto do dia, o valor pode variar mais
MATCH_DAYS = 7  # a distância entre o dia previsto e o dia em que o banco lançou
SUGGEST_LAST = 3  # quantos lançamentos do modelo entram na média sugerida
_CENTS = Decimal("0.01")
_NAME = re.compile(r"[A-Z0-9]*[A-Z][A-Z0-9]{2,}")  # três letras ou mais, não só número


@dataclass(frozen=True, slots=True)
class Suggestion:
    amount: Decimal  # com sinal, no sentido do modelo
    count: int  # quantos lançamentos entraram na média


def suggest_amount(model: Decimal, posted: Sequence[Decimal]) -> Suggestion | None:
    """O valor sugerido para "outro valor": a média dos últimos `SUGGEST_LAST` lançamentos que
    o modelo criou (`posted`, do mais recente ao mais antigo), arredondada em centavos (meio
    para o par). Só entram os do mesmo sentido do modelo: um lançamento editado para o outro
    lado, ou zerado, não diz nada sobre o próximo. `None` sem histórico ou quando a média é o
    próprio valor do modelo (o botão "Lançar" já faz isso)."""
    same_way = [value for value in posted if value * model > 0][:SUGGEST_LAST]
    if not same_way:
        return None
    average = (sum(same_way, Decimal(0)) / len(same_way)).quantize(_CENTS, ROUND_HALF_EVEN)
    return None if average == model else Suggestion(average, len(same_way))


def occurrence_date(month: YearMonth, day: int) -> date:
    """O dia pedido no mês; em mês mais curto, o último dia (31 em fevereiro vira 28 ou 29)."""
    return date(month.year, month.month, min(day, calendar.monthrange(month.year, month.month)[1]))


@dataclass(frozen=True, slots=True)
class RecurringRule:
    day: int
    every: int  # a cada quantos meses (1 a 60)
    start: YearMonth
    end: YearMonth | None = None

    def __post_init__(self) -> None:
        if not 1 <= self.day <= MAX_DAY:
            raise ValueError("day must be between 1 and 31")
        self._schedule()  # valida N e o fim

    def _schedule(self) -> Recurrence:
        return Recurrence(start=self.start, every=self.every, end=self.end)

    def months(self, first: YearMonth, last: YearMonth) -> list[YearMonth]:
        """Os meses de [first, last] em que acontece, em ordem."""
        return occurrences(self._schedule(), first, last)

    def on(self, month: YearMonth) -> date | None:
        """A data do mês, ou `None` se a agenda não passa por ele."""
        return occurrence_date(month, self.day) if self.months(month, month) else None


@dataclass(frozen=True, slots=True)
class Pending:
    key: uuid.UUID
    account_id: uuid.UUID
    amount: Decimal  # com sinal: saída negativa, entrada positiva
    on: date
    words: frozenset[str] = frozenset()  # `name_words` da descrição


@dataclass(frozen=True, slots=True)
class Arrived:
    key: uuid.UUID
    account_id: uuid.UUID
    amount: Decimal  # com sinal
    on: date
    words: frozenset[str] = frozenset()


def name_words(description: str) -> frozenset[str]:
    """As palavras que dizem de quem é a conta ("PIX ENVIADO - ENERGISA" → ENERGISA)."""
    return frozenset(_NAME.findall(normalize(description))) - GENERIC_WORDS


def match_arrived(
    pending: Sequence[Pending], arrived: Sequence[Arrived]
) -> dict[uuid.UUID, uuid.UUID]:
    """Ocorrência → lançamento que já a realizou. Os pares com o mesmo nome primeiro e, em cada
    grupo, os de valor mais perto; cada lançamento e cada ocorrência entram em um par só.

    Não monta todos os pares (modelos vezes lançamentos do mês): de cada palavra e de cada dia
    saem só os `len(pending)` lançamentos mais perto do valor, porque os outros modelos tomam no
    máximo um lançamento cada."""
    k = len(pending)
    # Conta, sentido, palavra do nome (`None` = qualquer) e dia (`None` = o mês inteiro).
    groups: dict[tuple[uuid.UUID, bool, str | None, int | None], list[tuple[Decimal, int]]] = {}
    for j, row in enumerate(arrived):
        day, side = row.on.toordinal(), row.amount > 0
        keys: list[tuple[str | None, int | None]] = [(None, day)]
        keys += [(word, on) for word in row.words for on in (None, day)]
        for word, on in keys:
            groups.setdefault((row.account_id, side, word, on), []).append((row.amount, j))
    for rows in groups.values():
        rows.sort()
    pairs: set[tuple[bool, Decimal, int, int]] = set()
    for i, item in enumerate(pending):
        day, side, size = item.on.toordinal(), item.amount > 0, abs(item.amount)
        near = range(day - MATCH_DAYS, day + MATCH_DAYS + 1)
        wanted: list[tuple[str | None, int | None, Decimal]] = [
            *((word, None, ARRIVED_TOLERANCE) for word in item.words),
            *((word, on, NAMED_TOLERANCE) for word in item.words for on in near),
            *((None, on, ARRIVED_TOLERANCE) for on in near),
        ]
        for word, on, tolerance in wanted:
            found = groups.get((item.account_id, side, word, on))
            if found is not None:
                close = _closest(found, item.amount, size * tolerance, k)
                pairs.update((word is None, dist, i, j) for dist, j in close)
    matched: dict[uuid.UUID, uuid.UUID] = {}
    used: set[int] = set()
    for _, _, i, j in sorted(pairs):
        if pending[i].key in matched or j in used:
            continue
        matched[pending[i].key] = arrived[j].key
        used.add(j)
    return matched


def _closest(
    rows: list[tuple[Decimal, int]], target: Decimal, reach: Decimal, k: int
) -> list[tuple[Decimal, int]]:
    return nearest([amount for amount, _ in rows], [j for _, j in rows], target, reach, k)


@dataclass(frozen=True, slots=True)
class Dated:
    """Uma linha do extrato ou um lançamento já feito: o dia e o valor com sinal. A conta
    é a mesma para todos (quem chama separa por conta)."""

    day: date
    amount: Decimal


class _Lines(NamedTuple):
    """As linhas do extrato por dia (ordinal): em cada dia duas listas ordenadas, (valor,
    posição) crescente e (menos o valor, posição) crescente, para andar para os dois lados
    a partir de um valor sem perder o desempate pela posição. `beyond` é maior que qualquer
    posição de linha."""

    days: dict[int, tuple[list[tuple[Decimal, int]], list[tuple[Decimal, int]]]]
    beyond: int


def _by_day(lines: Sequence[Dated]) -> _Lines:
    days: dict[int, list[tuple[Decimal, int]]] = {}
    for i, item in enumerate(lines):
        days.setdefault(item.day.toordinal(), []).append((item.amount, i))
    return _Lines(
        {
            day: (sorted(rows), sorted((-amount, i) for amount, i in rows))
            for day, rows in days.items()
        },
        len(lines),
    )


_Pair = tuple[Decimal, int, int, int]  # (distância do valor, distância em dias, lançamento, linha)


def _tolerated(entry: Dated) -> tuple[Decimal, Decimal]:
    """Os valores que servem para o lançamento: até 10% de diferença (o sentido sai daqui,
    porque a faixa nunca cruza o zero)."""
    reach = abs(entry.amount) * ARRIVED_TOLERANCE
    return entry.amount - reach, entry.amount + reach


def _is_covered(settled: dict[int, list[Decimal]], entry: Dated) -> bool:
    """Já há uma linha importada antes a até 7 dias do lançamento e com valor que serve."""
    low, high = _tolerated(entry)
    day = entry.day.toordinal()
    return any(
        (on_day := settled.get(d)) is not None
        and bisect_left(on_day, low) < bisect_right(on_day, high)
        for d in range(day - MATCH_DAYS, day + MATCH_DAYS + 1)
    )


def _candidates(lines: _Lines, entry: Dated, j: int, keep: int) -> list[_Pair]:
    """Os `keep` melhores pares do lançamento `j`: de cada dia da janela só as linhas de
    valor mais perto (para cima e para baixo do valor do lançamento) e depois as melhores."""
    low, high = _tolerated(entry)
    day = entry.day.toordinal()
    beyond = lines.beyond
    found: list[_Pair] = []
    for d in range(day - MATCH_DAYS, day + MATCH_DAYS + 1):
        if d not in lines.days:
            continue
        up, down = lines.days[d]
        above = bisect_left(up, (entry.amount, -1))
        for amount, i in up[above : min(bisect_right(up, (high, beyond)), above + keep)]:
            found.append((abs(amount - entry.amount), abs(d - day), j, i))
        below = bisect_right(down, (-entry.amount, beyond))
        for negated, i in down[below : min(bisect_right(down, (-low, beyond)), below + keep)]:
            found.append((abs(-negated - entry.amount), abs(d - day), j, i))
    return heapq.nsmallest(keep, found)


def match_posted(
    incoming: Sequence[Dated], posted: Sequence[Dated], settled: Sequence[Dated] = ()
) -> dict[int, int]:
    """Linha do extrato (posição em `incoming`) → lançamento que um recorrente já criou
    (posição em `posted`), quando a linha é o mesmo pagamento: mesmo sentido, valor até 10%
    diferente e até 7 dias de distância. Um lançamento já coberto por uma linha importada
    antes (`settled`) não leva outra. Os pares mais próximos (valor, depois dia) primeiro;
    cada linha e cada lançamento entram em um par só.

    O custo não cresce com o tamanho do extrato: as linhas ficam indexadas por dia e por
    valor (busca binária), então linha de sentido oposto ou de valor longe nem é olhada, e
    cada lançamento guarda só os melhores candidatos de cada dia da janela. Só os
    lançamentos a até 14 dias disputam as mesmas linhas, então cada um precisa apenas desse
    número de candidatos (ele mesmo incluído); os outros não chegam a ser usados, e o
    resultado é o do pareamento completo."""
    lines = _by_day(incoming)
    covered: dict[int, list[Decimal]] = {}
    for item in settled:
        covered.setdefault(item.day.toordinal(), []).append(item.amount)
    for amounts in covered.values():
        amounts.sort()
    posted_days = sorted(entry.day.toordinal() for entry in posted)
    pairs: list[_Pair] = []
    for j, entry in enumerate(posted):
        if _is_covered(covered, entry):
            continue
        day = entry.day.toordinal()
        keep = bisect_right(posted_days, day + 2 * MATCH_DAYS) - bisect_left(
            posted_days, day - 2 * MATCH_DAYS
        )
        pairs.extend(_candidates(lines, entry, j, keep))
    pairs.sort()
    matched: dict[int, int] = {}
    used: set[int] = set()
    for _, _, j, i in pairs:
        if i in matched or j in used:
            continue
        matched[i] = j
        used.add(j)
    return matched
