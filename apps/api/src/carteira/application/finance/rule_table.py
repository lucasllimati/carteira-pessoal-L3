"""Criar muitas regras de uma vez, coladas da planilha da pessoa, com prévia.

- Texto que já tem regra (para todas as contas e valores) fica como está; repetido na tabela,
  vale a primeira linha.
- Categoria que a pessoa não tem: criada (de gasto) só com `create_categories`; sem isso, a
  linha fica de fora.
- Grava tudo junto e aplica aos lançamentos uma vez só.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from carteira.adapters.persistence.models import FinanceRuleRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.categorize import apply_new_rules, rules
from carteira.application.finance.context import DESCRIPTION, PATTERN, RULE_TITLE, Finance
from carteira.application.finance.named_categories import (
    Missing,
    category_finder,
    create_missing,
    missing_named,
)
from carteira.application.finance.tags import clean_tags
from carteira.application.finance.transactions import MAX_RULES, MAX_TITLE, MIN_PATTERN
from carteira.application.limits import require_room
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.rule_table import TableLine, parse_table
from carteira.domain.finance.rules import MAX_PATTERN, Rule, pick
from carteira.domain.finance.text import normalize

MAX_NAME = 40

type Status = Literal["new", "new_category", "exists", "repeated", "invalid"]


@dataclass(frozen=True, slots=True)
class LineResult:
    line: TableLine
    status: Status
    message: str = ""


@dataclass(frozen=True, slots=True)
class TablePreview:
    lines: list[LineResult]
    new_categories: list[str]
    changed: int  # quantos lançamentos mudariam de categoria, com as que faltam já criadas


@dataclass(frozen=True, slots=True)
class TableResult:
    created: int
    recategorized: int


@dataclass(frozen=True, slots=True)
class _Ready:
    line: TableLine
    pattern: str
    kind: CategoryKind
    category_id: uuid.UUID | None
    subcategory_id: uuid.UUID | None
    tags: tuple[str, ...]


def _problem(line: TableLine, pattern: str) -> str:
    if len(pattern) < MIN_PATTERN:
        return f"O texto precisa de pelo menos {MIN_PATTERN} caracteres."
    if not normalize(line.category):
        return "Falta a categoria."
    if max(len(line.category), len(line.subcategory)) > MAX_NAME:
        return f"Categoria e subcategoria: até {MAX_NAME} caracteres."
    if len(line.title) > MAX_TITLE:
        return f"Nome: até {MAX_TITLE} caracteres."
    try:
        clean_tags([line.tag] if line.tag else [])
    except InvalidFinanceInputError as exc:
        return str(exc)
    return ""


def _read(fin: Finance, text: str) -> tuple[list[LineResult], list[_Ready]]:
    lines = parse_table(text)
    if not lines:
        raise InvalidFinanceInputError("Cole as linhas da sua planilha, com texto e categoria.")
    if len(lines) > MAX_RULES:
        raise InvalidFinanceInputError(f"Até {MAX_RULES} linhas de cada vez.")
    find = category_finder(fin)
    have = {
        rule.pattern
        for rule in rules(fin)
        if rule.account_id is None and rule.min_amount is None and rule.max_amount is None
    }
    seen: set[str] = set()
    results, ready = [], []
    for line in lines:
        pattern = normalize(line.pattern)[:MAX_PATTERN].strip()
        if problem := _problem(line, pattern):
            results.append(LineResult(line, "invalid", problem))
            continue
        if pattern in seen or pattern in have:
            results.append(LineResult(line, "repeated" if pattern in seen else "exists"))
            continue
        seen.add(pattern)
        # O nome de uma categoria de receita só vale se não houver uma de gasto igual.
        kind = CategoryKind.EXPENSE
        category, subcategory = find(kind, line)
        if category is None and find(CategoryKind.INCOME, line)[0] is not None:
            kind = CategoryKind.INCOME
            category, subcategory = find(kind, line)
        tags = tuple(clean_tags([line.tag] if line.tag else []))
        ready.append(_Ready(line, pattern, kind, category, subcategory, tags))
        lacks = category is None or (bool(line.subcategory) and subcategory is None)
        results.append(LineResult(line, "new_category" if lacks else "new"))
    return results, ready


def _missing(fin: Finance, ready: Sequence[_Ready]) -> list[Missing]:
    return missing_named(fin, [(item.kind, item.line) for item in ready])


def preview_table(fin: Finance, text: str) -> TablePreview:
    results, ready = _read(fin, text)
    now = datetime.now(UTC)
    new = {
        rule.id: rule
        for rule in (
            Rule(
                id=uuid.uuid4(),
                pattern=item.pattern,
                category_id=item.category_id or uuid.uuid4(),
                account_id=None,
                min_amount=None,
                max_amount=None,
                created_at=now,
                direction="out" if item.kind is CategoryKind.EXPENSE else "in",
            )
            for item in ready
        )
    }
    every = [*rules(fin), *new.values()]
    changed = 0
    for row in fin.repo.transactions(fin.user_id):
        if row.transfer_id is not None or row.category_source == "manual":
            continue
        text_of = normalize(fin.open(DESCRIPTION, row.description))
        winner = pick(every, text_of, row.account_id, row.amount)
        if winner is not None and winner.id in new and winner.category_id != row.category_id:
            changed += 1
    return TablePreview(results, [item.label for item in _missing(fin, ready)], changed)


def create_table(fin: Finance, text: str, *, create_categories: bool) -> TableResult:
    fin.repo.lock_user(fin.user_id)
    _, ready = _read(fin, text)
    if create_categories:
        create_missing(fin, _missing(fin, ready))
        _, ready = _read(fin, text)
    ready = [item for item in ready if item.category_id is not None]
    require_room(fin.repo.count_rules(fin.user_id), len(ready), MAX_RULES)
    ids = set()
    for item in ready:
        row = fin.repo.add_rule(
            FinanceRuleRow(
                user_id=fin.user_id,
                pattern=fin.seal(PATTERN, item.pattern),
                category_id=item.category_id,
                subcategory_id=item.subcategory_id,
                title=fin.seal(RULE_TITLE, item.line.title) if item.line.title else None,
                tags=list(item.tags),
                reconciled=False,
            )
        )
        ids.add(row.id)
    changed = apply_new_rules(fin, [rule for rule in rules(fin) if rule.id in ids]) if ids else 0
    fin.audit.record(fin.user_id, "finance.rule_created", f"{len(ids)} regras da tabela")
    return TableResult(len(ids), changed)
