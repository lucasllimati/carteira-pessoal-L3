"""Criar as subcategorias prontas que a pessoa escolher e usá-las no que já está no app.

- **Lista:** o que o app sugere, dizendo o que ela já tem (pelo nome, sem acento nem caixa).
- **Criar:** só o que é da lista e só o que falta; repetir não duplica.
- **Preencher:** nos últimos `MONTHS` meses, o lançamento que já tem a categoria e está sem
  subcategoria ganha a que o texto lembra. A categoria nunca muda, e o que ela escolheu fica.
"""

import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.models import FinanceTransactionRow
from carteira.application.finance.accounts import (
    create_category,
    ensure_categories,
    set_category_neutral,
)
from carteira.application.finance.automatic import MONTHS
from carteira.application.finance.context import DESCRIPTION, Finance, FinanceNotFoundError
from carteira.application.finance.subcategories import (
    SubcategoryInput,
    create_subcategory,
    set_nature,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import NEUTRAL_CATEGORIES, CategoryKind
from carteira.domain.finance.starter import STARTERS, Starter, by_words
from carteira.domain.finance.text import normalize

type Key = tuple[CategoryKind, str, str]
type SubcategoryOf = Callable[[uuid.UUID, str], uuid.UUID | None]


@dataclass(frozen=True, slots=True)
class StarterView:
    item: Starter
    has_category: bool
    owned: bool


def _owned(
    fin: Finance,
) -> tuple[dict[tuple[CategoryKind, str], uuid.UUID], set[tuple[uuid.UUID, str]]]:
    categories = {
        (CategoryKind(c.kind), normalize(c.name)): c.id for c in fin.repo.categories(fin.user_id)
    }
    return categories, {
        (s.category_id, normalize(s.name)) for s in fin.repo.subcategories(fin.user_id)
    }


def list_starters(fin: Finance) -> list[StarterView]:
    ensure_categories(fin)
    categories, subs = _owned(fin)
    found = []
    for item in STARTERS:
        category = categories.get((item.kind, normalize(item.category)))
        owned = category is not None and (category, normalize(item.name)) in subs
        found.append(StarterView(item, category is not None, owned))
    return found


def create_starters(fin: Finance, keys: Sequence[Key]) -> int:
    """Cria as escolhidas (e a categoria que faltar). Devolve quantas subcategorias nasceram."""
    fin.repo.lock_user(fin.user_id)
    known = {(item.kind, item.category, item.name): item for item in STARTERS}
    if any(key not in known for key in keys):
        raise FinanceNotFoundError("Subcategoria pronta não encontrada.")
    ensure_categories(fin)
    categories, subs = _owned(fin)
    made = 0
    for item in (known[key] for key in dict.fromkeys(keys)):
        where = (item.kind, normalize(item.category))
        category = categories.get(where)
        if category is None:
            category = categories[where] = create_category(fin, item.kind, item.category)
            if item.nature is not None:
                set_nature(fin, category, item.nature)
            if item.category in NEUTRAL_CATEGORIES:
                set_category_neutral(fin, category, neutral=True)
        if (category, normalize(item.name)) in subs:
            continue
        create_subcategory(fin, category, SubcategoryInput(item.name, item.nature, item.is_fixed))
        made += 1
    return made


def subcategory_finder(fin: Finance) -> SubcategoryOf:
    """Quem responde (categoria, texto normalizado) → a subcategoria da pessoa, se o texto diz."""
    names = {normalize(item.category): item.category for item in STARTERS}
    categories = {
        c.id: (CategoryKind(c.kind), names[normalize(c.name)])
        for c in fin.repo.categories(fin.user_id)
        if normalize(c.name) in names
    }
    subs = {(s.category_id, normalize(s.name)): s.id for s in fin.repo.subcategories(fin.user_id)}

    def find(category_id: uuid.UUID, text: str) -> uuid.UUID | None:
        if (known := categories.get(category_id)) is None:
            return None
        name = by_words(*known, text)
        return None if name is None else subs.get((category_id, normalize(name)))

    return find


def fill_rows(fin: Finance, rows: Iterable[FinanceTransactionRow]) -> int:
    """Põe a subcategoria nos que têm categoria e estão sem ela. Devolve quantos mudaram."""
    find = subcategory_finder(fin)
    groups: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for row in rows:
        if row.category_id is None or row.subcategory_id is not None:
            continue
        text = normalize(fin.open(DESCRIPTION, row.description))
        if (sub := find(row.category_id, text)) is not None:
            groups[sub].append(row.id)
    for sub, ids in groups.items():
        fin.repo.set_subcategory(fin.user_id, ids, sub)
    return sum(len(ids) for ids in groups.values())


def fill_history(fin: Finance, today: date) -> int:
    fin.repo.lock_user(fin.user_id)
    start = YearMonth.from_date(today).shift(-MONTHS).first_day()
    changed = fill_rows(fin, fin.repo.transactions(fin.user_id, start=start))
    fin.audit.record(fin.user_id, "finance.subcategories_filled", f"{changed} lançamentos")
    return changed
