"""Categorias pelo nome que a pessoa escreveu (planilha dela ou tabela de palavras-chave).

"mercado", "Mercado" e "MERCADO" são a mesma. O que ela ainda não tem só é criado com o OK
dela, e a prévia mostra os nomes antes.
"""

import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from carteira.application.finance.accounts import create_category
from carteira.application.finance.context import Finance
from carteira.application.finance.subcategories import SubcategoryInput, create_subcategory
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.text import normalize


class Named(Protocol):
    @property
    def category(self) -> str: ...
    @property
    def subcategory(self) -> str: ...


type Found = tuple[uuid.UUID | None, uuid.UUID | None]


@dataclass(frozen=True, slots=True)
class Missing:
    kind: CategoryKind
    category: str
    subcategory: str = ""

    @property
    def label(self) -> str:
        return f"{self.category} / {self.subcategory}" if self.subcategory else self.category


def kind_of(amount: Decimal, *, card: bool) -> CategoryKind:
    """No cartão, o que entra é estorno: também é categoria de gasto."""
    return CategoryKind.EXPENSE if amount < 0 or card else CategoryKind.INCOME


def category_finder(fin: Finance) -> Callable[[CategoryKind, Named], Found]:
    categories = {
        (CategoryKind(c.kind), normalize(c.name)): c.id for c in fin.repo.categories(fin.user_id)
    }
    subs = {(s.category_id, normalize(s.name)): s.id for s in fin.repo.subcategories(fin.user_id)}

    def find(kind: CategoryKind, item: Named) -> Found:
        category = categories.get((kind, normalize(item.category))) if item.category else None
        if category is None or not item.subcategory:
            return category, None
        return category, subs.get((category, normalize(item.subcategory)))

    return find


def missing_named(fin: Finance, items: Iterable[tuple[CategoryKind, Named]]) -> list[Missing]:
    """As que faltam, uma vez cada, na ordem em que aparecem."""
    find = category_finder(fin)
    found: dict[tuple[CategoryKind, str, str], Missing] = {}
    for kind, item in items:
        name, sub = normalize(item.category), normalize(item.subcategory)
        if not name:
            continue
        category, subcategory = find(kind, item)
        if category is None:
            found.setdefault((kind, name, ""), Missing(kind, item.category))
        if sub and subcategory is None:
            found.setdefault((kind, name, sub), Missing(kind, item.category, item.subcategory))
    return list(found.values())


def create_missing(fin: Finance, missing: Sequence[Missing]) -> None:
    for item in missing:
        if not item.subcategory:
            create_category(fin, item.kind, item.category)
    find = category_finder(fin)
    for item in missing:
        if item.subcategory:
            category, _ = find(item.kind, item)
            if category is not None:
                create_subcategory(fin, category, SubcategoryInput(item.subcategory))
