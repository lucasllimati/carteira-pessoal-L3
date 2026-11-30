"""Regras de categoria aplicadas aos lançamentos e transferências desfeitas (ADR 0014).

Separado de `transactions.py` para contas e importações usarem sem ciclo de import.
"""

import uuid
from collections.abc import Iterable

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import DESCRIPTION, PATTERN, Finance
from carteira.domain.finance.rules import Rule, pick
from carteira.domain.finance.text import normalize


def rules(fin: Finance) -> list[Rule]:
    """As regras decifradas, com a direção do tipo da categoria (gasto: saídas;
    receita: entradas)."""
    kinds = {row.id: row.kind for row in fin.repo.categories(fin.user_id)}
    return [
        Rule(
            id=row.id,
            pattern=fin.open(PATTERN, row.pattern),
            category_id=row.category_id,
            account_id=row.account_id,
            min_amount=row.min_amount,
            max_amount=row.max_amount,
            created_at=row.created_at,
            direction="out" if kinds.get(row.category_id) == "expense" else "in",
        )
        for row in fin.repo.rules(fin.user_id)
    ]


def recompute(
    fin: Finance, rows: Iterable[FinanceTransactionRow], current: list[Rule] | None = None
) -> int:
    """A categoria das regras nestes lançamentos (os de escolha manual e os de
    transferência ficam). Grava em lote, por categoria de destino. Quantos mudaram."""
    current = rules(fin) if current is None else current
    changes: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    for row in rows:
        if row.category_source == "manual" or row.transfer_id is not None:
            continue
        text = normalize(fin.open(DESCRIPTION, row.description))
        rule = pick(current, text, row.account_id, row.amount)
        target = rule.category_id if rule else None
        if target != row.category_id:
            changes.setdefault(target, []).append(row.id)
    for target, ids in changes.items():
        fin.repo.set_category(fin.user_id, ids, target, "rule" if target else None)
    return sum(len(ids) for ids in changes.values())


def reapply_rules(fin: Finance) -> int:
    """A categoria das regras em todo lançamento sem escolha manual (e fora de
    transferência), depois de uma regra nova. Devolve quantos mudaram."""
    return recompute(fin, fin.repo.transactions(fin.user_id))


def unlink_group(fin: Finance, group: uuid.UUID) -> int:
    """Desfaz a ligação e devolve as regras aos lados que ficam. Quantos lados havia."""
    members = list(fin.repo.transactions_where(fin.user_id, transfer_id=group))
    fin.repo.unlink_transfer(fin.user_id, group)
    recompute(fin, members)
    return len(members)
