"""Regras de categoria aplicadas aos lançamentos e transferências desfeitas (ADR 0014).

Separado de `transactions.py` para contas e importações usarem sem ciclo de import.
"""

import uuid
from collections.abc import Collection, Iterable

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.context import DESCRIPTION, PATTERN, RULE_TITLE, TITLE, Finance
from carteira.domain.finance.rules import Rule, pick, strip_numbers
from carteira.domain.finance.text import normalize

MAX_TAGS = 5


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
            title=fin.open(RULE_TITLE, row.title) if row.title else None,
            subcategory_id=row.subcategory_id,
            tags=tuple(row.tags),
            reconciled=row.reconciled,
        )
        for row in fin.repo.rules(fin.user_id)
    ]


def add_tags(tags: Iterable[str], more: Iterable[str]) -> list[str]:
    """As da regra depois das da pessoa, sem repetir e até o limite."""
    found: dict[str, str] = {}
    for tag in (*tags, *more):
        found.setdefault(tag.casefold(), tag)
    return list(found.values())[:MAX_TAGS]


def _fill(fin: Finance, row: FinanceTransactionRow, rule: Rule) -> None:
    """O que mais a regra põe. Só completa: nome, etiqueta e subcategoria da pessoa ficam."""
    if rule.title and row.title is None:
        row.title = fin.seal(TITLE, rule.title)
    if rule.tags and (tags := add_tags(row.tags, rule.tags)) != row.tags:
        row.tags = tags
    if rule.reconciled:
        row.reconciled = True
    if rule.subcategory_id and row.subcategory_id is None and row.category_id == rule.category_id:
        row.subcategory_id = rule.subcategory_id


def recompute(
    fin: Finance, rows: Iterable[FinanceTransactionRow], current: list[Rule] | None = None
) -> int:
    """A regra que vale em cada um: a categoria (a escolhida à mão fica) e o que mais ela põe,
    também nos de escolha à mão. A automática só sai para dar lugar a uma regra. Transferência
    fica como está. Grava em lote, por categoria de destino. Quantos mudaram de categoria."""
    current = rules(fin) if current is None else current
    changes: dict[uuid.UUID | None, list[uuid.UUID]] = {}
    extras: list[tuple[FinanceTransactionRow, Rule]] = []
    for row in rows:
        if row.transfer_id is not None:
            continue
        text = normalize(fin.open(DESCRIPTION, row.description))
        rule = pick(current, text, row.account_id, row.amount)
        if rule is not None and rule.has_extras:
            extras.append((row, rule))
        if row.category_source == "manual" or (row.category_source == "auto" and rule is None):
            continue
        target = rule.category_id if rule else None
        if target != row.category_id or (rule and row.category_source == "auto"):
            changes.setdefault(target, []).append(row.id)
    for target, ids in changes.items():
        fin.repo.set_category(fin.user_id, ids, target, "rule" if target else None)
    for row, rule in extras:  # depois da categoria: a subcategoria é dela
        _fill(fin, row, rule)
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


def apply_new_rules(fin: Finance, new: Collection[Rule]) -> int:
    """Regras novas ou mudadas: só os lançamentos em que uma delas casa podem mudar; neles a
    escolha vale entre todas."""
    extras = any(rule.has_extras for rule in new)
    candidates = []
    for row in fin.repo.transactions(fin.user_id):
        if row.transfer_id is not None or (row.category_source == "manual" and not extras):
            continue
        text = normalize(fin.open(DESCRIPTION, row.description))
        stripped = strip_numbers(text)
        if any(rule.matches(text, row.account_id, row.amount, stripped) for rule in new):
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
