"""Provento por cota (ADR 0023): o total segue a posição no fim da data com.

- `rescale_income`: refaz os proventos por cota dos ativos cujo ledger acabou de mudar.
  Chamado por `revalidate`, que toda escrita no ledger já chama (negociação criada,
  editada ou excluída, importação e seu desfazer, evento, nota): o provento fica igual
  ao ledger dentro da mesma transação. Sem cotas na data com, a linha fica como está e
  a central de inconsistências avisa (`domain.portfolio.issues.income_issues`).
- A chave de dedupe do manual leva o valor (`income_fields`); ao refazer, a linha ganha
  a primeira chave livre dos campos novos, como numa edição. Linhas iguais no mesmo lote
  não pegam a mesma chave; as consultas e o UPDATE são em lote (custo fixo por escrita).
- O estimado do Yahoo (ADR 0025) também é por cota e segue a posição; sem cotas, sai. Em
  dólar, o total é o líquido dos 30% retidos nos EUA e o bruto é refeito junto.
- Total que não cabe nos limites (`check_income_ranges`) ou arredonda a zero: fica.
"""

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import replace
from decimal import Decimal

from carteira.adapters.persistence.repositories import LedgerRepository, to_income_event
from carteira.application.dedupe import free_keys, income_fields
from carteira.application.limits import ValueOutOfRangeError, check_income_ranges
from carteira.domain.income import PerShareRow, rescale
from carteira.domain.income_estimates import withheld_abroad
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import quantities_at


def rescale_income(
    ledger: LedgerRepository,
    user_id: uuid.UUID,
    codes: Iterable[str],
    entries: Sequence[LedgerEntry],
) -> None:
    """Refaz os proventos por cota dos ativos `codes` (código de hoje); `entries` é o ledger
    inteiro deles, vazio quando o ativo perdeu o último lançamento."""
    income = ledger.income()
    rows = income.per_share_rows(user_id, codes)
    if not rows:
        return
    by_id = {row.id: row for row in rows}
    plan = rescale(
        [
            PerShareRow(
                row.id,
                row.ticker,
                row.ex_date,
                row.per_share,
                row.quantity,
                row.amount,
                # O lançado à mão por cota é o que a pessoa diz que recebeu: sem desconto.
                withheld_abroad(Currency(row.currency), row.ex_date)
                if row.origin == "auto"
                else Decimal(0),
            )
            for row in rows
            if row.ex_date is not None and row.per_share is not None and row.quantity is not None
        ],
        quantities_at(entries, [(row.ticker, row.ex_date) for row in rows if row.ex_date]),
    )
    fitted: list[tuple[uuid.UUID, Decimal, Decimal, tuple[str, ...]]] = []
    estimated: list[tuple[uuid.UUID, Decimal, Decimal, str]] = []
    for change in plan.changes:
        stored = to_income_event(by_id[change.id])
        event = replace(
            stored,
            quantity=change.quantity,
            amount=Money(change.amount, stored.amount.currency),
            gross=None if change.gross is None else Money(change.gross, stored.amount.currency),
        )
        try:
            check_income_ranges([event])
        except ValueOutOfRangeError:
            continue  # o total não cabe: a linha fica como está
        key = by_id[change.id].dedupe_key
        if by_id[change.id].origin == "auto":
            # A chave do estimado é a do histórico (ADR 0025), sem o valor: não muda.
            estimated.append((change.id, change.quantity, change.amount, key))
        else:
            fitted.append((change.id, change.quantity, change.amount, income_fields(event)))
    # Estimado sem cotas na data com não existe: sai (o lançado à mão fica e a central avisa).
    income.delete_ids(user_id, [i for i in plan.without_position if by_id[i].origin == "auto"])
    income.rescale_rows(
        user_id, estimated, gross={change.id: change.gross for change in plan.changes}
    )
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
