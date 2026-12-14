"""Provento por cota (ADR 0023): o total segue a posição no fim da data com.

- `held_on`: quantidade de cada ativo no fim de cada data pedida, refeita do ledger.
- `rescale_income`: refaz os proventos por cota dos ativos cujo ledger acabou de mudar.
  Chamado por `revalidate`, que toda escrita no ledger já chama (negociação criada,
  editada ou excluída, importação e seu desfazer, evento, nota): o provento fica igual
  ao ledger dentro da mesma transação. Sem cotas na data com, a linha fica como está e
  a central de inconsistências avisa (`domain.portfolio.issues.income_issues`).
- A chave de dedupe do manual leva o valor (`income_fields`); ao refazer, a linha ganha
  a primeira chave livre dos campos novos, como numa edição.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import LedgerRepository, to_income_event
from carteira.application.dedupe import first_free_key, income_fields
from carteira.domain.income import PerShareRow, rescale
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import Money
from carteira.domain.portfolio.position import positions_at


def held_on(
    entries: Sequence[LedgerEntry], wanted: Iterable[tuple[str, date]]
) -> dict[tuple[str, date], Decimal]:
    """Quantidade no fim de cada data (ausente = sem posição), numa passada pelo ledger."""
    pairs = set(wanted)
    days = sorted({day for _, day in pairs})
    pictures = dict(zip(days, positions_at(entries, days), strict=True))
    held: dict[tuple[str, date], Decimal] = {}
    for ticker, day in pairs:
        position = pictures[day].get(ticker)
        if position is not None and position.quantity > 0:
            held[(ticker, day)] = position.quantity
    return held


def rescale_income(
    ledger: LedgerRepository, user_id: uuid.UUID, entries: Sequence[LedgerEntry]
) -> None:
    """Refaz os proventos por cota dos ativos de `entries` (o ledger inteiro deles)."""
    if not entries:
        return
    income = ledger.income()
    rows = income.per_share_rows(user_id, {entry.ticker for entry in entries})
    if not rows:
        return
    by_id = {row.id: row for row in rows}
    plan = rescale(
        [
            PerShareRow(row.id, row.ticker, row.ex_date, row.per_share, row.quantity, row.amount)
            for row in rows
            if row.ex_date is not None and row.per_share is not None and row.quantity is not None
        ],
        held_on(entries, {(row.ticker, row.ex_date) for row in rows if row.ex_date is not None}),
    )
    changes: list[tuple[uuid.UUID, Decimal, Decimal, str]] = []
    for change in plan.changes:
        row = by_id[change.id]
        event = to_income_event(row)
        event = replace(
            event, quantity=change.quantity, amount=Money(change.amount, event.amount.currency)
        )
        own = row.dedupe_key

        def taken(keys: list[str], own: str = own) -> set[str]:
            return income.existing_keys(user_id, keys) - {own}

        key = first_free_key(income_fields(event), taken)
        changes.append((change.id, change.quantity, change.amount, key))
    income.rescale_rows(user_id, changes)
