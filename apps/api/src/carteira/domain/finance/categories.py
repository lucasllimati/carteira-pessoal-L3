"""Categorias padrão de Finanças (editáveis pela pessoa) e a de sobra de cada tipo."""

from dataclasses import dataclass
from enum import StrEnum


class CategoryKind(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"


@dataclass(frozen=True, slots=True)
class DefaultCategory:
    kind: CategoryKind
    name: str


_EXPENSES = (
    "Moradia",
    "Contas da casa",
    "Alimentação",
    "Mercado",
    "Transporte",
    "Saúde",
    "Educação",
    "Lazer",
    "Compras",
    "Assinaturas",
    "Viagem",
    "Pets",
    "Presentes e doações",
    "Impostos e taxas",
    "Outros",
)
_INCOMES = ("Salário", "Rendimentos", "Reembolsos", "Outras receitas")
_FALLBACK = {CategoryKind.EXPENSE: "Outros", CategoryKind.INCOME: "Outras receitas"}

DEFAULT_CATEGORIES: tuple[DefaultCategory, ...] = tuple(
    DefaultCategory(CategoryKind.EXPENSE, name) for name in _EXPENSES
) + tuple(DefaultCategory(CategoryKind.INCOME, name) for name in _INCOMES)


def fallback_name(kind: CategoryKind) -> str:
    """Para onde vão lançamentos, regras e previsões de uma categoria apagada."""
    return _FALLBACK[kind]
