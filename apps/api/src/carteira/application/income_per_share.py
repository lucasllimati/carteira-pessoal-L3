"""Provento por cota (ADR 0023): o total segue a posição no fim da data com.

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
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

from carteira.adapters.persistence.repositories import LedgerRepository, to_income_event
from carteira.application.dedupe import free_keys, income_fields
from carteira.application.limits import ValueOutOfRangeError, check_income_ranges
from carteira.domain.income import PerShareRow, rescale
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import Money
from carteira.domain.portfolio.position import quantities_at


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
        quantities_at(entries, [(row.ticker, row.ex_date) for row in rows if row.ex_date]),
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
    # As chaves velhas do lote ficam livres (o repositório as solta antes de gravar) e duas
    # linhas iguais não pegam a mesma; as consultas são do lote, não uma por linha.
    freed = {by_id[row_id].dedupe_key for row_id, *_ in fitted}
    keys = free_keys(
        [fields for *_, fields in fitted],
        lambda wanted: income.existing_keys(user_id, wanted) - freed,
    )
    changes = [
        (row_id, quantity, amount, key)
        for (row_id, quantity, amount, _), key in zip(fitted, keys, strict=True)
    ]
    income.rescale_rows(user_id, changes)
