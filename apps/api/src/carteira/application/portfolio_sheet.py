"""Baixar as compras e vendas da carteira em planilha, editar fora e enviar de volta.

Duas etapas, e só a segunda grava:
1. `plan_sheet` compara o arquivo com a carteira e devolve o antes e depois de cada linha;
2. `apply_sheet` recebe o mesmo arquivo com a impressão digital (`fingerprint`) do que a
   pessoa viu. Sob a trava da pessoa, compara de novo: se a carteira ou o arquivo mudou
   nesse meio tempo, nada é gravado e ela confere outra vez.

Como cada linha encontra o lançamento dela:
- pelo `id` da planilha. Linha copiada (id repetido): a igual ao que está salvo (ou a
  primeira) é a original e as outras são novas;
- sem id, ou com id que não é desta carteira (planilha de outra carteira, lançamento já
  excluído): primeiro um lançamento idêntico ainda livre, depois o único com o mesmo
  ativo, dia, operação e moeda. Sem par, entra como novo. Por isso reenviar a mesma
  planilha não duplica nada.

O que está na carteira e não está no arquivo só sai com pedido explícito, e nunca quando o
arquivo tem linha com erro ou não tem a coluna `id`.
"""

import hashlib
import uuid
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from decimal import Context, Decimal
from typing import Literal

from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.portfolio_sheet.parser import (
    SheetFile,
    SheetRow,
    parse_portfolio_sheet,
)
from carteira.adapters.connectors.portfolio_sheet.writer import (
    EXCEL_DIGITS,
    sheet_csv,
    sheet_xlsx,
)
from carteira.adapters.persistence.models import TradeRow
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.application.asset_settings import forget_orphans
from carteira.application.dedupe import free_keys, trade_fields
from carteira.application.limits import (
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    MAX_TRADES_PER_USER,
    ValueOutOfRangeError,
    check_trade_ranges,
    require_room,
)
from carteira.application.revalidate import revalidate
from carteira.application.trades import change_rows
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.ticker_alias import resolve

SheetFormat = Literal["xlsx", "csv"]
ChangeKind = Literal["update", "create", "delete"]
# Correções gravadas de uma vez, sob a trava da pessoa.
MAX_SHEET_UPDATES = 5_000
_EXCEL = Context(prec=EXCEL_DIGITS)


class SheetUnreadableError(DomainError):
    """Planilha sem nenhuma linha que dê para ler."""


class SheetChangedError(DomainError):
    """A carteira ou o arquivo mudou depois da conferência."""


@dataclass(frozen=True, slots=True)
class SheetChange:
    key: str  # estável entre a conferência e a gravação do mesmo arquivo
    kind: ChangeKind
    line: int | None  # linha da planilha; `None` em quem saiu dela
    before: Trade | None
    after: Trade | None
    row: TradeRow | None


@dataclass(frozen=True, slots=True)
class SheetPlan:
    updates: tuple[SheetChange, ...]
    creates: tuple[SheetChange, ...]
    missing: tuple[SheetChange, ...]
    unchanged: int
    unknown_ids: int  # linhas com id que não é desta carteira
    can_delete_missing: bool
    errors: tuple[ParseError, ...]  # no máximo `MAX_LINE_ERRORS`
    error_total: int
    portfolio_id: uuid.UUID | None

    @property
    def fingerprint(self) -> str:
        """Resumo do que a pessoa confere: muda se qualquer antes ou depois mudar."""
        digest = hashlib.sha256()
        for change in (*self.updates, *self.creates, *self.missing):
            sides = [trade_fields(t) if t else () for t in (change.before, change.after)]
            row = change.row
            kept = (row.id, row.import_id, row.is_settlement_date) if row else ()
            digest.update(repr((change.key, kept, sides)).encode())
        end = (self.portfolio_id, self.unchanged, self.can_delete_missing)
        digest.update(repr(end).encode())
        return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class SheetApplied:
    updated: int
    created: int
    deleted: int


def _trade_of(row: TradeRow) -> Trade:
    currency = Currency(row.currency)
    return Trade(
        trade_date=row.trade_date,
        ticker=row.ticker,
        side=TradeSide(row.side),
        quantity=row.quantity,
        unit_price=Money(row.unit_price, currency),
        fees=Money(row.fees, currency),
    )


def export_sheet(
    repo: LedgerRepository, audit: AuditRepository, user_id: uuid.UUID, file_format: SheetFormat
) -> bytes:
    """As compras e vendas da carteira, da mais antiga para a mais nova."""
    rows = [(row.id, _trade_of(row)) for row in repo.list_trade_rows(user_id)]
    content = sheet_xlsx(rows) if file_format == "xlsx" else sheet_csv(rows)
    audit.record(user_id, "trades.exported", f"{len(rows)} lançamento(s), {file_format}")
    return content


def _keep_if_same(saved: Decimal, typed: Decimal) -> Decimal:
    """O Excel guarda 15 algarismos: igual até ali é o mesmo número, não uma correção."""
    return saved if _EXCEL.plus(saved) == _EXCEL.plus(typed) else typed


def _aligned(saved: Trade, typed: Trade) -> Trade:
    currency = typed.unit_price.currency
    return replace(
        typed,
        quantity=_keep_if_same(saved.quantity, typed.quantity),
        unit_price=Money(_keep_if_same(saved.unit_price.amount, typed.unit_price.amount), currency),
        fees=Money(_keep_if_same(saved.fees.amount, typed.fees.amount), currency),
    )


def _natural(trade: Trade) -> tuple[object, ...]:
    return (trade.trade_date, trade.ticker, trade.side, trade.unit_price.currency)


def _rounded(trade: Trade) -> tuple[object, ...]:
    numbers = (trade.quantity, trade.unit_price.amount, trade.fees.amount)
    return (*_natural(trade), *(_EXCEL.plus(number) for number in numbers))


class _Matcher:
    """Casa as linhas da planilha com os lançamentos salvos (ver o topo do módulo)."""

    def __init__(self, saved: Sequence[TradeRow]) -> None:
        self.saved = {row.id: (row, _trade_of(row)) for row in saved}
        self.pairs: list[tuple[SheetRow, TradeRow]] = []
        self.free = dict.fromkeys(self.saved)  # ordenado: o mais antigo primeiro

    def _take(self, line: SheetRow, row_id: uuid.UUID) -> None:
        self.pairs.append((line, self.saved[row_id][0]))
        del self.free[row_id]

    def by_id(self, lines: Iterable[SheetRow]) -> list[SheetRow]:
        groups: dict[uuid.UUID, list[SheetRow]] = defaultdict(list)
        rest: list[SheetRow] = []
        for line in lines:
            if line.row_id in self.saved:
                groups[line.row_id].append(line)
            else:
                rest.append(line)
        for row_id, copies in groups.items():
            wanted = _rounded(self.saved[row_id][1])
            original = next((c for c in copies if _rounded(c.trade) == wanted), copies[0])
            self._take(original, row_id)
            rest += [copy for copy in copies if copy is not original]
        return sorted(rest, key=lambda line: line.line)

    def _by(
        self,
        lines: list[SheetRow],
        key: Callable[[Trade], tuple[object, ...]],
        *,
        only_single: bool,
    ) -> list[SheetRow]:
        pool: dict[tuple[object, ...], deque[uuid.UUID]] = defaultdict(deque)
        for row_id in self.free:
            pool[key(self.saved[row_id][1])].append(row_id)
        wanted = Counter(key(line.trade) for line in lines)
        rest: list[SheetRow] = []
        for line in lines:
            name = key(line.trade)
            found = pool.get(name)
            if not found or (only_single and (len(found) != 1 or wanted[name] != 1)):
                rest.append(line)
            else:
                self._take(line, found.popleft())
        return rest

    def by_content(self, lines: list[SheetRow]) -> list[SheetRow]:
        return self._by(self._by(lines, _rounded, only_single=False), _natural, only_single=True)


def _within_ranges(
    lines: Iterable[SheetRow], parsed: SheetFile, mapping: dict[str, str]
) -> list[SheetRow]:
    """Linhas cujos valores cabem no banco, já com o código de hoje do ativo (ADR 0013)."""
    good: list[SheetRow] = []
    for line in lines:
        try:
            check_trade_ranges([line.trade])
        except ValueOutOfRangeError as exc:
            parsed.add_error(line.line, str(exc))
            continue
        ticker = resolve(mapping, line.trade.ticker)
        good.append(replace(line, trade=replace(line.trade, ticker=ticker)))
    return good


def plan_sheet(repo: LedgerRepository, user_id: uuid.UUID, content: bytes) -> SheetPlan:
    parsed: SheetFile = parse_portfolio_sheet(content)
    lines = _within_ranges(parsed.rows, parsed, dict(repo.ticker_aliases(user_id)))
    if not lines:
        first = parsed.errors[0].message if parsed.errors else "Arquivo vazio."
        raise SheetUnreadableError(f"Nenhum lançamento válido na planilha. {first}")

    matcher = _Matcher(repo.list_trade_rows(user_id))
    unknown = sum(1 for x in lines if x.row_id is not None and x.row_id not in matcher.saved)
    new = matcher.by_content(matcher.by_id(lines))

    updates: list[SheetChange] = []
    for line, row in sorted(matcher.pairs, key=lambda pair: pair[0].line):
        before = matcher.saved[row.id][1]
        after = _aligned(before, line.trade)
        if after != before:
            updates.append(SheetChange(f"u{line.line}", "update", line.line, before, after, row))
    if len(updates) > MAX_SHEET_UPDATES:
        raise SheetUnreadableError(
            f"São {len(updates)} correções de uma vez; o limite é {MAX_SHEET_UPDATES}. "
            "Envie em partes."
        )
    return SheetPlan(
        updates=tuple(updates),
        creates=tuple(
            SheetChange(f"c{line.line}", "create", line.line, None, line.trade, None)
            for line in new
        ),
        missing=tuple(
            SheetChange(f"d{row_id.hex}", "delete", None, trade, None, row)
            for row_id in matcher.free
            for row, trade in (matcher.saved[row_id],)
        ),
        unchanged=len(matcher.pairs) - len(updates),
        unknown_ids=unknown,
        can_delete_missing=parsed.has_ids and not parsed.error_total,
        errors=tuple(parsed.errors),
        error_total=parsed.error_total,
        portfolio_id=repo.portfolio_id,
    )


def apply_sheet(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    content: bytes,
    *,
    fingerprint: str,
    skipped: Collection[str],
    delete_missing: bool,
) -> SheetApplied:
    """Grava as mudanças conferidas, menos as desmarcadas. Tudo ou nada."""
    repo.lock_user(user_id)
    plan = plan_sheet(repo, user_id, content)
    if plan.fingerprint != fingerprint:
        raise SheetChangedError(
            "A carteira ou o arquivo mudou desde a conferência. Nada foi gravado: confira de novo."
        )
    skip = set(skipped)
    updates = [change for change in plan.updates if change.key not in skip]
    creates = [change for change in plan.creates if change.key not in skip]
    removing = plan.missing if delete_missing and plan.can_delete_missing else ()
    deletes = [change.row for change in removing if change.row and change.key not in skip]
    if not updates and not creates and not deletes:
        raise SheetUnreadableError("Nenhuma mudança escolhida.")

    touched = {row.ticker for row in deletes}
    if deletes:
        remembered = sum(1 for row in deletes if row.import_id is not None)
        require_room(repo.count_exclusions(user_id), remembered, MAX_IMPORT_EXCLUSIONS_PER_USER)
        repo.delete_trades(user_id, deletes)
    require_room(repo.count_trades(user_id), len(creates), MAX_TRADES_PER_USER)

    touched |= {change.before.ticker for change in updates if change.before is not None}
    edits = [(change.row, change.after) for change in updates if change.row and change.after]
    touched |= {trade.ticker for _, trade in edits}
    touched |= {trade.ticker for trade in change_rows(repo, user_id, edits)}
    new = [change.after for change in creates if change.after is not None]
    touched |= {trade.ticker for trade in new}
    keys = free_keys(
        [trade_fields(trade) for trade in new], lambda k: repo.existing_keys(user_id, k)
    )
    repo.add_trades(user_id, None, list(zip(new, keys, strict=True)))
    repo.reapply_aliases(user_id, touched)
    # Uma conferência só, com tudo gravado: a ordem das linhas não importa. Erro desfaz tudo.
    revalidate(repo, user_id, touched)
    forget_orphans(repo, audit, user_id)
    audit.record(
        user_id,
        "trades.sheet_applied",
        f"{len(updates)} corrigido(s), {len(new)} novo(s), {len(deletes)} excluído(s)",
    )
    return SheetApplied(updated=len(updates), created=len(new), deleted=len(deletes))
