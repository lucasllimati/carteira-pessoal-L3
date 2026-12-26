"""Caixinhas: tirar do gasto e da receita o que foi guardado e o que voltou.

- **Achar:** os lançamentos em reais, fora de cartão e de transferência, cujo texto é de
  caixinha (`domain/finance/savings.py`) e que ainda contam nos totais.
- **Confirmar:** cria (ou reaproveita) duas categorias fora dos totais, uma para cada lado,
  uma regra por texto, para os próximos extratos, e muda os lançamentos já gravados. Vale
  também para os que a pessoa tinha categorizado à mão: é ela quem confirma. A origem fica
  `rule`, então apagar a regra desfaz.
- O saldo da conta não muda: o dinheiro saiu dela de verdade.
- O rendimento vem junto no resgate; o extrato não separa, então ele também fica fora.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceRuleRow, FinanceTransactionRow
from carteira.application.finance.accounts import (
    MAX_CATEGORIES,
    InvalidFinanceInputError,
    ensure_categories,
)
from carteira.application.finance.categorize import rules
from carteira.application.finance.context import DESCRIPTION, PATTERN, Finance
from carteira.application.finance.transactions import MAX_RULES, MIN_PATTERN
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.rules import MAX_PATTERN
from carteira.domain.finance.savings import (
    BOX_TEXTS,
    STORED_CATEGORY,
    TAKEN_CATEGORY,
    BoxText,
    Side,
    box_text,
    find_box,
)
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

_KINDS = {
    "out": (CategoryKind.EXPENSE, STORED_CATEGORY),
    "in": (CategoryKind.INCOME, TAKEN_CATEGORY),
}


@dataclass(frozen=True, slots=True)
class Moved:
    """Guardado e retirado, os dois positivos, e quantos lançamentos somam."""

    stored: Decimal = Decimal(0)
    taken: Decimal = Decimal(0)
    count: int = 0

    def plus(self, amount: Decimal) -> "Moved":
        return Moved(
            self.stored - min(amount, Decimal(0)),
            self.taken + max(amount, Decimal(0)),
            self.count + 1,
        )


@dataclass(frozen=True, slots=True)
class BoxGroup:
    pattern: str
    moved: Moved


@dataclass(frozen=True, slots=True)
class Savings:
    found: list[BoxGroup]  # ainda contam como gasto ou receita
    month: Moved  # já fora dos totais, no mês pedido


def _pattern(raw: str) -> str:
    text = normalize(raw)[:MAX_PATTERN].strip()
    if len(text) < MIN_PATTERN:
        raise InvalidFinanceInputError(f"Texto da caixinha: pelo menos {MIN_PATTERN} caracteres.")
    return text


def _counted(
    fin: Finance, texts: tuple[BoxText, ...]
) -> list[tuple[BoxText, FinanceTransactionRow]]:
    """Os lançamentos de caixinha que ainda entram nos totais."""
    accounts = {
        a.id
        for a in fin.repo.accounts(fin.user_id)
        if a.currency == Currency.BRL.value and a.kind != AccountKind.CREDIT_CARD.value
    }
    if not accounts:
        return []
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    found = []
    for row in fin.repo.transactions(fin.user_id, account_ids=accounts):
        if row.transfer_id is not None or row.category_id in neutral:
            continue
        box = find_box(texts, normalize(fin.open(DESCRIPTION, row.description)), row.amount)
        if box is not None:
            found.append((box, row))
    return found


def _groups(pairs: Sequence[tuple[BoxText, FinanceTransactionRow]]) -> list[BoxGroup]:
    groups: dict[str, Moved] = {}
    for box, row in pairs:
        groups[box.pattern] = groups.get(box.pattern, Moved()).plus(row.amount)
    return [BoxGroup(pattern, moved) for pattern, moved in groups.items()]


def savings(fin: Finance, month: YearMonth) -> Savings:
    names = {(kind.value, name) for kind, name in _KINDS.values()}
    ours = {
        c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral and (c.kind, c.name) in names
    }
    brl = {a.id for a in fin.repo.accounts(fin.user_id) if a.currency == Currency.BRL.value}
    moved = Moved()
    for row in fin.repo.transactions(fin.user_id, start=month.first_day(), end=month.last_day()):
        if row.category_id in ours and row.account_id in brl:
            moved = moved.plus(row.amount)
    return Savings(_groups(_counted(fin, BOX_TEXTS)), moved)


def _categories(fin: Finance) -> dict[str, uuid.UUID]:
    """As duas categorias fora dos totais, criadas se faltam."""
    ensure_categories(fin)
    wanted = [(kind.value, name) for kind, name in _KINDS.values()]
    have = {(c.kind, c.name) for c in fin.repo.categories(fin.user_id)}
    missing = [item for item in wanted if item not in have]
    require_room(fin.repo.count_categories(fin.user_id), len(missing), MAX_CATEGORIES)
    fin.repo.add_categories(fin.user_id, missing)
    rows = {(c.kind, c.name): c for c in fin.repo.categories(fin.user_id)}
    for item in wanted:
        rows[item].is_neutral = True
    return {side: rows[kind.value, name].id for side, (kind, name) in _KINDS.items()}


def own_money_category(fin: Finance, side: Side) -> uuid.UUID:
    """A categoria fora dos totais do dinheiro que saiu para guardar ou voltou para a conta."""
    return _categories(fin)[side]


def leave_out(fin: Finance, raw: Sequence[str]) -> int:
    """Confirma: guardar e tirar da caixinha deixam de contar. Quantos lançamentos mudaram."""
    texts = tuple(box_text(pattern) for pattern in dict.fromkeys(_pattern(item) for item in raw))
    fin.repo.lock_user(fin.user_id)
    pairs = _counted(fin, texts)
    target = _categories(fin)
    have = {(r.pattern, r.category_id) for r in rules(fin) if r.account_id is None}
    new = [
        (box.pattern, category)
        for box in texts
        for side, category in target.items()
        if box.side in {None, side} and (box.pattern, category) not in have
    ]
    require_room(fin.repo.count_rules(fin.user_id), len(new), MAX_RULES)
    for pattern, category in new:
        fin.repo.add_rule(
            FinanceRuleRow(
                user_id=fin.user_id, pattern=fin.seal(PATTERN, pattern), category_id=category
            )
        )
    for side, category in target.items():
        ids = [row.id for _, row in pairs if (row.amount < 0) == (side == "out")]
        fin.repo.set_category(fin.user_id, ids, category, "rule")
    fin.audit.record(fin.user_id, "finance.savings_left_out", "caixinha fora dos totais")
    return len(pairs)
