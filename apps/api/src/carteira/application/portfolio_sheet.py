"""Baixar a carteira em planilha, editar fora e enviar de volta (ADR 0024).

O Excel leva duas abas, compras e vendas e proventos; o CSV, só a primeira. Duas etapas, e
só a segunda grava:
1. `plan_sheet` compara o arquivo com a carteira e devolve o antes e depois de cada linha
   (`sheet_matching` diz como cada linha encontra o que está salvo);
2. `apply_sheet` recebe o mesmo arquivo com a impressão digital (`fingerprint`) do que a
   pessoa viu. Sob a trava da pessoa, compara de novo: se a carteira ou o arquivo mudou
   nesse meio tempo, nada é gravado e ela confere outra vez.

Aba que não está no arquivo não é comparada. O que está na carteira e não está na aba só
sai com pedido explícito, e nunca quando a aba tem linha com erro, não tem a coluna `id`
ou não tem nenhuma linha.
"""

import hashlib
import uuid
from collections.abc import Collection
from dataclasses import dataclass, replace
from typing import Literal

from carteira.adapters.connectors.portfolio_sheet.parser import parse_portfolio_sheet
from carteira.adapters.connectors.portfolio_sheet.tab import SheetTab
from carteira.adapters.connectors.portfolio_sheet.writer import sheet_csv, sheet_xlsx
from carteira.adapters.persistence.models import TradeRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    to_income_event,
)
from carteira.application.asset_settings import forget_orphans
from carteira.application.dedupe import free_keys, trade_fields
from carteira.application.income_sheet import (
    IncomePlan,
    apply_income,
    plan_income,
    saved_income,
)
from carteira.application.limits import (
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    MAX_TRADES_PER_USER,
    ValueOutOfRangeError,
    check_trade_ranges,
    require_room,
)
from carteira.application.revalidate import revalidate
from carteira.application.sheet_matching import (
    Key,
    SheetChange,
    SheetUnreadableError,
    TabPlan,
    TabRules,
    excel_round,
    keep_if_same,
    plan_tab,
)
from carteira.application.trades import change_rows
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.ticker_alias import resolve

SheetFormat = Literal["xlsx", "csv"]
type TradeChange = SheetChange[Trade, TradeRow]
type TradePlan = TabPlan[Trade, TradeRow]


class SheetChangedError(DomainError):
    """A carteira ou o arquivo mudou depois da conferência."""


@dataclass(frozen=True, slots=True)
class SheetPlan:
    trades: TradePlan
    income: IncomePlan | None  # `None`: o arquivo não tem a aba
    portfolio_id: uuid.UUID | None

    @property
    def fingerprint(self) -> str:
        """Resumo do que a pessoa confere: muda se qualquer antes ou depois mudar."""
        digest = hashlib.sha256()
        for change in self.trades.changes:
            sides = [trade_fields(t) if t else () for t in (change.before, change.after)]
            row = change.row
            kept = (row.id, row.import_id, row.is_settlement_date) if row else ()
            digest.update(repr((change.key, kept, sides)).encode())
        for item in self.income.changes if self.income else ():
            saved = (item.row.id, item.row.import_id) if item.row else ()
            digest.update(repr((item.key, saved, item.before, item.after)).encode())
        tabs = [
            (tab.unchanged, tab.can_delete_missing) if tab else None
            for tab in (self.trades, self.income)
        ]
        digest.update(repr((self.portfolio_id, tabs)).encode())
        return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class TabApplied:
    updated: int
    created: int
    deleted: int


@dataclass(frozen=True, slots=True)
class SheetApplied:
    trades: TabApplied
    income: TabApplied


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
    """As compras e vendas da carteira, das mais antigas para as mais novas, e no Excel
    também os proventos."""
    trades = [(row.id, _trade_of(row)) for row in repo.list_trade_rows(user_id)]
    summary = plural.count(len(trades), "lançamento")
    if file_format == "csv":
        content = sheet_csv(trades)
    else:
        income = [(row.id, to_income_event(row)) for row in saved_income(repo.income(), user_id)]
        content = sheet_xlsx(trades, income)
        summary += f" e {plural.count(len(income), 'provento')}"
    audit.record(user_id, "trades.exported", f"{summary}, {file_format}")
    return content


def _align(saved: Trade, typed: Trade) -> Trade:
    currency = typed.unit_price.currency
    return replace(
        typed,
        quantity=keep_if_same(saved.quantity, typed.quantity),
        unit_price=Money(keep_if_same(saved.unit_price.amount, typed.unit_price.amount), currency),
        fees=Money(keep_if_same(saved.fees.amount, typed.fees.amount), currency),
    )


def _natural(trade: Trade) -> Key:
    return (trade.trade_date, trade.ticker, trade.side, trade.unit_price.currency)


def _rounded(trade: Trade) -> Key:
    numbers = (trade.quantity, trade.unit_price.amount, trade.fees.amount)
    return (*_natural(trade), *(excel_round(number) for number in numbers))


_RULES = TabRules[Trade, TradeRow](natural=_natural, rounded=_rounded, align=_align)


def _plan_trades(repo: LedgerRepository, user_id: uuid.UUID, tab: SheetTab[Trade]) -> TradePlan:
    """Só linhas cujos valores cabem no banco, com o código de hoje do ativo (ADR 0013)."""
    mapping = repo.ticker_aliases(user_id)
    good = []
    for line in tab.rows:
        try:
            check_trade_ranges([line.value])
        except ValueOutOfRangeError as exc:
            tab.add_error(line.line, str(exc))
            continue
        code = resolve(mapping, line.value.ticker)
        good.append(replace(line, value=replace(line.value, ticker=code), written=line.value))
    tab.rows = good
    saved = [(row.id, row, _trade_of(row)) for row in repo.list_trade_rows(user_id)]
    return plan_tab(tab, saved, _RULES)


def plan_sheet(repo: LedgerRepository, user_id: uuid.UUID, content: bytes) -> SheetPlan:
    parsed = parse_portfolio_sheet(content)
    trades = _plan_trades(repo, user_id, parsed.trades) if parsed.trades else TabPlan()
    income = plan_income(repo, user_id, parsed.income) if parsed.income else None
    tabs = [tab for tab in (parsed.trades, parsed.income) if tab]
    if not any(tab.rows for tab in tabs):
        first = next((e.message for tab in tabs for e in tab.errors), "Arquivo vazio.")
        raise SheetUnreadableError(f"Nenhuma linha válida na planilha. {first}")
    return SheetPlan(trades, income, repo.portfolio_id)


def apply_sheet(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    content: bytes,
    *,
    fingerprint: str,
    skipped: Collection[str],
    delete_missing: bool,
    delete_missing_income: bool = False,
) -> SheetApplied:
    """Grava as mudanças conferidas, menos as desmarcadas. Tudo ou nada, nas duas abas."""
    repo.lock_user(user_id)
    plan = plan_sheet(repo, user_id, content)
    if plan.fingerprint != fingerprint:
        raise SheetChangedError(
            "A carteira ou o arquivo mudou desde a conferência. Nada foi gravado: confira de novo."
        )
    skip = set(skipped)
    trades = _chosen(plan.trades, skip, delete_missing=delete_missing)
    income = _chosen(plan.income or TabPlan(), skip, delete_missing=delete_missing_income)
    if not trades.changes and not income.changes:
        raise SheetUnreadableError("Nenhuma mudança escolhida.")

    _apply_trades(repo, user_id, trades)
    # Depois das compras e vendas: o provento por cota usa a posição que elas deixaram.
    apply_income(
        repo, user_id, updates=income.updates, creates=income.creates, deletes=income.missing
    )
    if trades.changes:
        forget_orphans(repo, audit, user_id)
    applied = SheetApplied(_applied(trades), _applied(income))
    audit.record(
        user_id,
        "trades.sheet_applied",
        f"{_summary(applied.trades)}; proventos: {_summary(applied.income)}",
    )
    return applied


def _chosen[V, R](plan: TabPlan[V, R], skip: set[str], *, delete_missing: bool) -> TabPlan[V, R]:
    def keep(changes: tuple[SheetChange[V, R], ...]) -> tuple[SheetChange[V, R], ...]:
        return tuple(change for change in changes if change.key not in skip)

    removing = plan.missing if delete_missing and plan.can_delete_missing else ()
    return TabPlan(keep(plan.updates), keep(plan.creates), keep(removing))


def _applied[V, R](chosen: TabPlan[V, R]) -> TabApplied:
    return TabApplied(len(chosen.updates), len(chosen.creates), len(chosen.missing))


def _summary(done: TabApplied) -> str:
    return (
        f"{plural.count(done.updated, 'corrigido')}, {plural.count(done.created, 'novo')}, "
        f"{plural.count(done.deleted, 'excluído')}"
    )


def _apply_trades(repo: LedgerRepository, user_id: uuid.UUID, chosen: TradePlan) -> None:
    if not chosen.changes:
        return
    deletes = [change.row for change in chosen.missing if change.row]
    touched = {row.ticker for row in deletes}
    if deletes:
        remembered = sum(1 for row in deletes if row.import_id is not None)
        require_room(repo.count_exclusions(user_id), remembered, MAX_IMPORT_EXCLUSIONS_PER_USER)
        repo.delete_trades(user_id, deletes)
    require_room(repo.count_trades(user_id), len(chosen.creates), MAX_TRADES_PER_USER)

    touched |= {change.before.ticker for change in chosen.updates if change.before is not None}
    edits = [(change.row, change.after) for change in chosen.updates if change.row and change.after]
    touched |= {trade.ticker for _, trade in edits}
    touched |= {trade.ticker for trade in change_rows(repo, user_id, edits)}
    # Guardado como foi digitado, igual à tela; `reapply_aliases` põe o código de hoje.
    new = [trade for change in chosen.creates if (trade := change.written or change.after)]
    touched |= {trade.ticker for trade in new}
    keys = free_keys(
        [trade_fields(trade) for trade in new], lambda k: repo.existing_keys(user_id, k)
    )
    repo.add_trades(user_id, None, list(zip(new, keys, strict=True)))
    repo.reapply_aliases(user_id, touched)
    # Uma conferência só, com tudo gravado: a ordem das linhas não importa. Erro desfaz tudo.
    revalidate(repo, user_id, touched)
