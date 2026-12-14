"""Provento por cota (ADR 0023): o total segue a posição no fim da data com.

- `held_on`: quantidade de cada ativo no fim de cada data pedida, refeita do ledger.
- `rescale_income`: refaz os proventos por cota dos ativos cujo ledger acabou de mudar.
  Chamado por `revalidate`, que toda escrita no ledger já chama (negociação criada,
  editada ou excluída, importação e seu desfazer, evento, nota): o provento fica igual
  ao ledger dentro da mesma transação. Sem cotas na data com, a linha fica como está e
  a central de inconsistências avisa (`domain.portfolio.issues.income_issues`).
- A chave de dedupe do manual leva o valor (`income_fields`); ao refazer, a linha ganha
  a primeira chave livre dos campos novos, como numa edição. Linhas iguais no mesmo lote
  não pegam a mesma chave; as consultas e o UPDATE são em lote (custo fixo por escrita).
- Total que não cabe nos limites (`check_income_ranges`) ou arredonda a zero: fica.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import replace
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.repositories import LedgerRepository, to_income_event
from carteira.application.dedupe import first_free_key, income_fields, key_for
from carteira.application.limits import ValueOutOfRangeError, check_income_ranges
from carteira.domain.income import PerShareRow, rescale
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import Money
from carteira.domain.portfolio.position import positions_at

_PREFETCH = 4  # ocorrências por linha buscadas de uma vez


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
    fitted: list[tuple[uuid.UUID, Decimal, Decimal, tuple[str, ...]]] = []
    for change in plan.changes:
        stored = to_income_event(by_id[change.id])
        event = replace(
            stored,
            quantity=change.quantity,
            amount=Money(change.amount, stored.amount.currency),
        )
        try:
            check_income_ranges([event])
        except ValueOutOfRangeError:
            continue  # o total não cabe: a linha fica como está
        fitted.append((change.id, change.quantity, change.amount, income_fields(event)))
    if not fitted:
        return
    # As chaves velhas do lote ficam livres (o repositório as solta antes de gravar) e
    # as já escolhidas no lote contam como tomadas: duas linhas iguais não colidem.
    freed = {by_id[row_id].dedupe_key for row_id, *_ in fitted}
    asked: set[str] = set()
    found: set[str] = set()
    assigned: set[str] = set()

    def taken(keys: list[str]) -> set[str]:
        unknown = [key for key in keys if key not in asked]
        if unknown:
            found.update(income.existing_keys(user_id, unknown) - freed)
            asked.update(unknown)
        return (found | assigned) & set(keys)

    # Uma consulta para as primeiras ocorrências de todas; as demais só se colidirem.
    taken([key_for(fields, n) for *_, fields in fitted for n in range(1, _PREFETCH + 1)])
    changes: list[tuple[uuid.UUID, Decimal, Decimal, str]] = []
    for row_id, quantity, amount, fields in fitted:
        key = first_free_key(fields, taken)
        assigned.add(key)
        changes.append((row_id, quantity, amount, key))
    income.rescale_rows(user_id, changes)
