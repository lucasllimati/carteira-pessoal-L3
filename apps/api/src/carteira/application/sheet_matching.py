"""Compara uma aba da planilha da carteira com o que está salvo, sem gravar nada.

Serve para compras e vendas e para proventos; cada um diz (`TabRules`) o que identifica
uma linha e o que conta como o mesmo valor. Como cada linha encontra o que está salvo:
- pelo `id` da planilha. Linha copiada (id repetido): a igual ao que está salvo (ou a
  primeira) é a original e as outras são novas;
- sem id, ou com id que não é desta carteira (planilha de outra carteira, item já
  excluído): primeiro um idêntico ainda livre, depois o único com os mesmos campos
  naturais (ativo, dia, tipo e moeda). Sem par, entra como novo. Por isso reenviar a mesma
  planilha não duplica nada.
"""

import uuid
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.portfolio_sheet.tab import SheetRow, SheetTab
from carteira.adapters.connectors.portfolio_sheet.writer import EXCEL_DIGITS
from carteira.domain.errors import DomainError

# Correções gravadas de uma vez em cada aba, sob a trava da pessoa.
MAX_SHEET_UPDATES = 5_000
_EXCEL = Context(prec=EXCEL_DIGITS)
type Key = tuple[object, ...]


class SheetUnreadableError(DomainError):
    """Planilha sem nenhuma linha que dê para ler."""


def excel_round(value: Decimal) -> Decimal:
    return _EXCEL.plus(value)


def keep_if_same(saved: Decimal, typed: Decimal) -> Decimal:
    """O Excel guarda 15 algarismos: igual até ali é o mesmo número, não uma correção."""
    return saved if excel_round(saved) == excel_round(typed) else typed


@dataclass(frozen=True, slots=True)
class SheetChange[V, R]:
    key: str  # estável entre a conferência e a gravação do mesmo arquivo
    line: int | None  # linha da planilha; `None` em quem saiu dela
    before: V | None
    after: V | None
    row: R | None
    written: V | None = None  # no novo: com o código como foi digitado (ADR 0013)


@dataclass(frozen=True, slots=True)
class TabRules[V, R]:
    natural: Callable[[V], Key]  # o que identifica a linha sem o id
    rounded: Callable[[V], Key]  # tudo, com os números como o Excel os guarda
    align: Callable[[V, V], V]  # (salvo, digitado): o digitado sem falsas diferenças
    refuse: Callable[[R, V], str | None] = lambda _row, _value: None  # correção proibida
    prefix: str = ""  # das chaves, para as duas abas não se misturarem


@dataclass(frozen=True, slots=True)
class TabPlan[V, R]:
    updates: tuple[SheetChange[V, R], ...] = ()
    creates: tuple[SheetChange[V, R], ...] = ()
    missing: tuple[SheetChange[V, R], ...] = ()
    unchanged: int = 0
    unknown_ids: int = 0  # linhas com id que não é desta carteira
    can_delete_missing: bool = False
    errors: tuple[ParseError, ...] = ()  # no máximo `MAX_LINE_ERRORS`
    error_total: int = 0
    pairs: tuple[tuple[V, V], ...] = ()  # (digitado, salvo) de cada linha com par

    @property
    def changes(self) -> tuple[SheetChange[V, R], ...]:
        return (*self.updates, *self.creates, *self.missing)


class _Matcher[V, R]:
    def __init__(self, saved: Iterable[tuple[uuid.UUID, R, V]], rules: TabRules[V, R]) -> None:
        self.rules = rules
        self.saved = {row_id: (row, value) for row_id, row, value in saved}
        self.pairs: list[tuple[SheetRow[V], uuid.UUID]] = []
        self.free = dict.fromkeys(self.saved)  # ordenado: o mais antigo primeiro

    def _take(self, line: SheetRow[V], row_id: uuid.UUID) -> None:
        self.pairs.append((line, row_id))
        del self.free[row_id]

    def by_id(self, lines: Iterable[SheetRow[V]]) -> list[SheetRow[V]]:
        groups: dict[uuid.UUID, list[SheetRow[V]]] = defaultdict(list)
        rest: list[SheetRow[V]] = []
        for line in lines:
            if line.row_id in self.saved:
                groups[line.row_id].append(line)
            else:
                rest.append(line)
        for row_id, copies in groups.items():
            wanted = self.rules.rounded(self.saved[row_id][1])
            original = next((c for c in copies if self.rules.rounded(c.value) == wanted), copies[0])
            self._take(original, row_id)
            rest += [copy for copy in copies if copy is not original]
        return sorted(rest, key=lambda line: line.line)

    def _by(
        self, lines: list[SheetRow[V]], key: Callable[[V], Key], *, only_single: bool
    ) -> list[SheetRow[V]]:
        pool: dict[Key, deque[uuid.UUID]] = defaultdict(deque)
        for row_id in self.free:
            pool[key(self.saved[row_id][1])].append(row_id)
        wanted = Counter(key(line.value) for line in lines)
        rest: list[SheetRow[V]] = []
        for line in lines:
            name = key(line.value)
            found = pool.get(name)
            if not found or (only_single and (len(found) != 1 or wanted[name] != 1)):
                rest.append(line)
            else:
                self._take(line, found.popleft())
        return rest

    def by_content(self, lines: list[SheetRow[V]]) -> list[SheetRow[V]]:
        rest = self._by(lines, self.rules.rounded, only_single=False)
        return self._by(rest, self.rules.natural, only_single=True)


def plan_tab[V, R](
    tab: SheetTab[V], saved: Sequence[tuple[uuid.UUID, R, V]], rules: TabRules[V, R]
) -> TabPlan[V, R]:
    """`saved`: id, linha do banco e valor de cada item da carteira, do mais antigo."""
    matcher = _Matcher(saved, rules)
    lines = tab.rows
    unknown = sum(1 for x in lines if x.row_id is not None and x.row_id not in matcher.saved)
    new = matcher.by_content(matcher.by_id(lines))

    updates: list[SheetChange[V, R]] = []
    refused = 0
    for line, row_id in sorted(matcher.pairs, key=lambda pair: pair[0].line):
        row, before = matcher.saved[row_id]
        after = rules.align(before, line.value)
        if after == before:
            continue
        reason = rules.refuse(row, after)
        if reason is not None:
            refused += 1
            tab.add_error(line.line, reason)
            continue
        key = f"{rules.prefix}u{line.line}"
        updates.append(SheetChange(key, line.line, before, after, row))
    if len(updates) > MAX_SHEET_UPDATES:
        raise SheetUnreadableError(
            f"São {len(updates)} correções de uma vez; o limite é {MAX_SHEET_UPDATES}. "
            "Envie em partes."
        )
    return TabPlan(
        updates=tuple(updates),
        creates=tuple(
            SheetChange(
                f"{rules.prefix}c{line.line}", line.line, None, line.value, None, line.written
            )
            for line in new
        ),
        missing=tuple(
            SheetChange(f"{rules.prefix}d{row_id.hex}", None, value, None, row)
            for row_id in matcher.free
            for row, value in (matcher.saved[row_id],)
        ),
        unchanged=len(matcher.pairs) - len(updates) - refused,
        unknown_ids=unknown,
        # Aba sem nenhuma linha boa não oferece excluir tudo.
        can_delete_missing=tab.has_ids and bool(lines) and not tab.error_total,
        errors=tuple(tab.errors),
        error_total=tab.error_total,
        pairs=tuple((line.value, matcher.saved[row_id][1]) for line, row_id in matcher.pairs),
    )
