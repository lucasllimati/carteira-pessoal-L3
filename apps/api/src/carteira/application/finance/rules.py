"""Tela de regras de categoria (Finanças F3c, plano 2026-11-23).

- **Regra feita à mão:** "descrição contém X" leva à categoria Y, opcionalmente só numa
  conta e numa faixa de valor (valor absoluto, de/até). O texto é normalizado e cifrado,
  como no "aplicar a parecidos".
- **Editar** mantém a data de criação (o desempate entre regras iguais continua o
  mesmo) e reaplica só aos lançamentos em que a regra antiga ou a nova casam.
- **Testar** mostra, antes de gravar, em quantos lançamentos a regra casa, quantos
  mudariam de categoria e quantos ficam por terem sido escolhidos à mão, com exemplos.
- **Além da categoria:** nome, subcategoria, etiquetas e a marca de conferido, sem apagar o que a
  pessoa escreveu (`categorize._fill`).
- Categoria escolhida à mão e transferências nunca mudam por regra.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceRuleRow
from carteira.application.finance.accounts import InvalidFinanceInputError, category_or_raise
from carteira.application.finance.categorize import apply_new_rules, recompute, rules
from carteira.application.finance.context import (
    DESCRIPTION,
    PATTERN,
    RULE_TITLE,
    TITLE,
    Finance,
    FinanceNotFoundError,
)
from carteira.application.finance.subcategories import require_in
from carteira.application.finance.tags import clean_tags
from carteira.application.finance.transactions import (
    MAX_RULES,
    MAX_TITLE,
    MIN_PATTERN,
    CategorizeResult,
    currencies,
)
from carteira.application.limits import require_room
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.rules import MAX_PATTERN, Entry, Rule, rule_effect
from carteira.domain.finance.text import normalize
from carteira.domain.money import Money

MAX_EXAMPLES = 5
_LIMIT = Decimal("1e13")


@dataclass(frozen=True, slots=True)
class RuleDraft:
    pattern: str
    category_id: uuid.UUID
    account_id: uuid.UUID | None
    min_amount: Decimal | None
    max_amount: Decimal | None
    title: str | None = None
    subcategory_id: uuid.UUID | None = None
    tags: tuple[str, ...] = ()
    reconciled: bool = False


@dataclass(frozen=True, slots=True)
class RuleExample:
    posted_on: date
    description: str
    amount: Money
    category_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class RulePreview:
    matched: int
    changed: int
    kept_manual: int
    examples: list[RuleExample]


def _cleaned(draft: RuleDraft) -> RuleDraft:
    """O nome e as etiquetas como vão ser gravados."""
    title = " ".join((draft.title or "").split())
    if len(title) > MAX_TITLE:
        raise InvalidFinanceInputError(f"Nome: até {MAX_TITLE} caracteres.")
    return replace(draft, title=title or None, tags=tuple(clean_tags(draft.tags)))


def _write(fin: Finance, row: FinanceRuleRow, draft: RuleDraft, text: str) -> None:
    row.pattern = fin.seal(PATTERN, text)
    row.category_id = draft.category_id
    row.account_id = draft.account_id
    row.min_amount = draft.min_amount
    row.max_amount = draft.max_amount
    row.title = fin.seal(RULE_TITLE, draft.title) if draft.title else None
    row.subcategory_id = draft.subcategory_id
    row.tags = list(draft.tags)
    row.reconciled = draft.reconciled


def _checked(fin: Finance, draft: RuleDraft) -> tuple[str, CategoryKind]:
    """O texto normalizado e o tipo da categoria, depois de validar tudo."""
    text = normalize(draft.pattern)[:MAX_PATTERN].strip()
    if len(text) < MIN_PATTERN:
        raise InvalidFinanceInputError(f"Texto da regra: pelo menos {MIN_PATTERN} caracteres.")
    kind = CategoryKind(category_or_raise(fin, draft.category_id).kind)
    if draft.account_id is not None and fin.repo.account(fin.user_id, draft.account_id) is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    if draft.subcategory_id is not None:
        require_in(fin, draft.category_id, draft.subcategory_id)
    for value in (draft.min_amount, draft.max_amount):
        if value is not None and (
            not Decimal(0) <= value < _LIMIT or value != value.quantize(Decimal("0.01"))
        ):
            raise InvalidFinanceInputError("Faixa de valor: valores positivos, até 2 casas.")
    if (
        draft.min_amount is not None
        and draft.max_amount is not None
        and draft.min_amount > draft.max_amount
    ):
        raise InvalidFinanceInputError("Faixa de valor: o mínimo passa do máximo.")
    return text, kind


def _as_rule(
    draft: RuleDraft, text: str, kind: CategoryKind, rule_id: uuid.UUID, created_at: datetime
) -> Rule:
    return Rule(
        id=rule_id,
        pattern=text,
        category_id=draft.category_id,
        account_id=draft.account_id,
        min_amount=draft.min_amount,
        max_amount=draft.max_amount,
        created_at=created_at,
        direction="out" if kind is CategoryKind.EXPENSE else "in",
        title=draft.title,
        subcategory_id=draft.subcategory_id,
        tags=draft.tags,
        reconciled=draft.reconciled,
    )


def create_rule(fin: Finance, draft: RuleDraft) -> CategorizeResult:
    """Uma regra nova feita na tela e aplicada aos lançamentos em que casa."""
    fin.repo.lock_user(fin.user_id)
    draft = _cleaned(draft)
    text, kind = _checked(fin, draft)
    require_room(fin.repo.count_rules(fin.user_id), 1, MAX_RULES)
    row = FinanceRuleRow(user_id=fin.user_id)
    _write(fin, row, draft, text)
    fin.repo.add_rule(row)
    fin.audit.record(fin.user_id, "finance.rule_created", "regra de categoria")
    changed = apply_new_rules(fin, [_as_rule(draft, text, kind, row.id, row.created_at)])
    return CategorizeResult(row.id, changed)


def update_rule(fin: Finance, rule_id: uuid.UUID, draft: RuleDraft) -> int:
    """Troca texto, categoria, conta ou faixa; reaplica onde a antiga ou a nova casam.
    Devolve quantos lançamentos mudaram de categoria."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.rule(fin.user_id, rule_id)
    if row is None:
        raise FinanceNotFoundError("Regra não encontrada.")
    old = next(r for r in rules(fin) if r.id == rule_id)
    draft = _cleaned(draft)
    text, kind = _checked(fin, draft)
    new = _as_rule(draft, text, kind, row.id, row.created_at)
    _write(fin, row, draft, text)
    fin.audit.record(fin.user_id, "finance.rule_updated", "regra de categoria")
    candidates = []
    for tx in fin.repo.transactions(fin.user_id):
        if tx.transfer_id is not None or (
            tx.category_source == "manual" and not (old.has_extras or new.has_extras)
        ):
            continue
        text_of = normalize(fin.open(DESCRIPTION, tx.description))
        was = old.matches(text_of, tx.account_id, tx.amount)
        if not was and not new.matches(text_of, tx.account_id, tx.amount):
            continue
        # O nome que a própria regra tinha posto dá lugar ao novo; o da pessoa fica.
        if (
            was
            and old.title
            and new.title != old.title
            and tx.title
            and fin.open(TITLE, tx.title) == old.title
        ):
            tx.title = None
        candidates.append(tx)
    return recompute(fin, candidates)


def preview_rule(fin: Finance, draft: RuleDraft, rule_id: uuid.UUID | None) -> RulePreview:
    """O que a regra faria (sem gravar nada). Com `rule_id`, como ficaria a regra editada."""
    draft = _cleaned(draft)
    text, kind = _checked(fin, draft)
    current = rules(fin)
    editing = next((r for r in current if r.id == rule_id), None)
    if rule_id is not None and editing is None:
        raise FinanceNotFoundError("Regra não encontrada.")
    candidate = _as_rule(
        draft,
        text,
        kind,
        rule_id or uuid.uuid4(),
        editing.created_at if editing else datetime.now(UTC),
    )
    others = [r for r in current if r.id != rule_id]
    money = currencies(fin)
    rows = [row for row in fin.repo.transactions(fin.user_id) if row.transfer_id is None]
    descriptions = [fin.open(DESCRIPTION, row.description) for row in rows]
    entries = [
        Entry(
            normalize(text_of),
            row.account_id,
            row.amount,
            row.category_id,
            row.category_source == "manual",
        )
        for row, text_of in zip(rows, descriptions, strict=True)
    ]
    effect = rule_effect(candidate, others, entries, limit=MAX_EXAMPLES)
    return RulePreview(
        matched=effect.matched,
        changed=effect.changed,
        kept_manual=effect.kept_manual,
        examples=[
            RuleExample(
                rows[i].posted_on,
                descriptions[i],
                Money(rows[i].amount, money[rows[i].account_id]),
                rows[i].category_id,
            )
            for i in effect.examples
        ],
    )
