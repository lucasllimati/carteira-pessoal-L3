"""Subcategorias (opcionais) e para que serve cada gasto, sempre da pessoa da sessão.

A natureza é da categoria; a subcategoria pode trocar. O "gasto fixo" da subcategoria vale para
os lançamentos dela em que a pessoa não disse outra coisa.
"""

import uuid
from dataclasses import dataclass

from carteira.adapters.persistence.models import FinanceSubcategoryRow
from carteira.application.finance.accounts import (
    category_or_raise,
    clean_name,
    ensure_categories,
)
from carteira.application.finance.context import (
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.limits import require_room
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.guide import subcategory_help
from carteira.domain.finance.nature import Nature

MAX_SUBCATEGORIES = 300
MAX_NAME = 40


@dataclass(frozen=True, slots=True)
class SubcategoryInput:
    name: str
    nature: Nature | None = None  # nulo = a da categoria
    is_fixed: bool = False


def list_subcategories(fin: Finance) -> list[FinanceSubcategoryRow]:
    return list(fin.repo.subcategories(fin.user_id))


def helps(fin: Finance) -> dict[uuid.UUID, str]:
    """Quando usar cada uma, pelo nome; a que a pessoa inventou não entra."""
    categories = {c.id: c for c in fin.repo.categories(fin.user_id)}
    found = {}
    for row in fin.repo.subcategories(fin.user_id):
        category = categories[row.category_id]
        if text := subcategory_help(CategoryKind(category.kind), category.name, row.name):
            found[row.id] = text
    return found


def _fill(fin: Finance, row: FinanceSubcategoryRow, data: SubcategoryInput) -> None:
    name = clean_name(data.name, MAX_NAME)
    if any(
        other.category_id == row.category_id
        and other.name.casefold() == name.casefold()
        and other.id != row.id
        for other in fin.repo.subcategories(fin.user_id)
    ):
        raise FinanceConflictError("Esta categoria já tem uma subcategoria com esse nome.")
    kind = category_or_raise(fin, row.category_id).kind
    row.name = name
    row.nature = data.nature.value if data.nature and kind == CategoryKind.EXPENSE else None
    row.is_fixed = data.is_fixed


def _row(fin: Finance, subcategory_id: uuid.UUID) -> FinanceSubcategoryRow:
    for row in fin.repo.subcategories(fin.user_id):
        if row.id == subcategory_id:
            return row
    raise FinanceNotFoundError("Subcategoria não encontrada.")


def require_in(fin: Finance, category_id: uuid.UUID | None, subcategory_id: uuid.UUID) -> None:
    if _row(fin, subcategory_id).category_id != category_id:
        raise FinanceConflictError("A subcategoria é de outra categoria.")


def create_subcategory(fin: Finance, category_id: uuid.UUID, data: SubcategoryInput) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)
    ensure_categories(fin)
    category_or_raise(fin, category_id)
    require_room(len(fin.repo.subcategories(fin.user_id)), 1, MAX_SUBCATEGORIES)
    row = FinanceSubcategoryRow(id=uuid.uuid4(), user_id=fin.user_id, category_id=category_id)
    _fill(fin, row, data)
    fin.repo.add_subcategory(row)
    fin.audit.record(fin.user_id, "finance.subcategory_created", "subcategoria")
    return row.id


def update_subcategory(fin: Finance, subcategory_id: uuid.UUID, data: SubcategoryInput) -> None:
    fin.repo.lock_user(fin.user_id)
    _fill(fin, _row(fin, subcategory_id), data)
    fin.audit.record(fin.user_id, "finance.subcategory_updated", "subcategoria")


def delete_subcategory(fin: Finance, subcategory_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    fin.repo.delete_subcategory(_row(fin, subcategory_id))
    fin.audit.record(fin.user_id, "finance.subcategory_deleted", "subcategoria")


def set_nature(fin: Finance, category_id: uuid.UUID, nature: Nature | None) -> None:
    fin.repo.lock_user(fin.user_id)
    row = category_or_raise(fin, category_id)
    if row.kind != CategoryKind.EXPENSE:
        raise FinanceConflictError("Só categoria de gasto tem natureza.")
    row.nature = nature.value if nature else None
    fin.audit.record(fin.user_id, "finance.category_nature", "para que serve a categoria")
