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


def unlink_groups(fin: Finance, groups: Iterable[uuid.UUID]) -> int:
    """Desfaz as transferências (num comando) e devolve os lados que ficam às regras,
    decifradas uma vez. Quantos lançamentos soltou."""
    wanted = set(groups)
    if not wanted:
        return 0
    members = list(fin.repo.transactions_where(fin.user_id, transfer_ids=wanted))
    released = fin.repo.unlink_transfers(fin.user_id, wanted)
    recompute(fin, members)
    return released


def apply_new_rule(fin: Finance, new: Rule) -> int:
    """Uma regra nova: só os lançamentos em que ela casa podem mudar; neles a escolha
    vale entre todas as regras. Linear (uma regra por linha), não regras vezes linhas."""
    candidates = []
    for row in fin.repo.transactions(fin.user_id):
        if row.category_source == "manual" or row.transfer_id is not None:
            continue
        if new.matches(
            normalize(fin.open(DESCRIPTION, row.description)), row.account_id, row.amount
        ):
            candidates.append(row)
    return recompute(fin, candidates)


def drop_rule_rows(fin: Finance, gone: Rule) -> int:
    """Uma regra apagada: só o que ela casava (da categoria dela, vindo de regra) muda."""
    touched = [
        row
        for row in fin.repo.transactions_where(
            fin.user_id, category_id=gone.category_id, source="rule"
        )
        if gone.matches(
            normalize(fin.open(DESCRIPTION, row.description)), row.account_id, row.amount
        )
    ]
    return recompute(fin, touched)
