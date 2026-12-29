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


# O saldo dela (compras menos devoluções, de sempre) é o "Te devem" do Resumo.
OWED_CATEGORY = "Para terceiros (a receber)"

# Entrada que devolve um gasto; enquanto não é ligada a ele, soma como receita.
REIMBURSED_CATEGORY = "Reembolsos"

# Criada com o primeiro ajuste de saldo e sempre fora dos totais: ajuste não é gasto nem renda.
ADJUSTMENT_CATEGORY = "Ajuste de saldo"

# O que anda dentro da conta da corretora (compra, venda, dinheiro que chega e sai): nem gasto, nem
# renda. Separada das caixinhas, para o envio do banco e a chegada lá não se anularem.
BROKER_CATEGORY = "Movimento da corretora"

# O valor que alguém emprestou à pessoa e que ela vai devolver: entra e sai sem ser renda nem gasto.
LOAN_CATEGORY = "Dinheiro emprestado"

# Sempre criadas fora dos totais.
NEUTRAL_CATEGORIES = frozenset({BROKER_CATEGORY, LOAN_CATEGORY})

# Fora dos totais, mas não é dinheiro guardado nem que voltou de uma caixinha.
NOT_SAVED = frozenset({ADJUSTMENT_CATEGORY, BROKER_CATEGORY, LOAN_CATEGORY})

_EXPENSES = (
    "Moradia",
    "Contas da casa",
    "Alimentação",
    "Mercado",
    "Transporte",
    "Saúde",
    "Cuidados pessoais",
    "Educação",
    "Lazer",
    "Compras",
    "Assinaturas",
    "Viagem",
    "Pets",
    "Presentes e doações",
    "Impostos e taxas",
    "Seguros",
    # O que você paga por alguém e espera de volta: o reembolso entra na mesma categoria e
    # abate (uma entrada em categoria de gasto conta como estorno); o que sobra é o que
    # ainda te devem.
    OWED_CATEGORY,
    "Outros",
)
_INCOMES = (
    "Salário",
    "Pró-labore",
    "Lucros e dividendos da empresa",
    "Freelas e serviços",
    "13º, férias e bônus",
    "Rendimentos",
    "Aluguéis recebidos",
    "Venda de bens",
    "Presentes recebidos",
    # Dívida cujo empréstimo não está no app; se está (em "Para terceiros"), a devolução
    # vai para lá e abate.
    "Dívidas recebidas",
    "Restituição de IR",
    "Cashback e prêmios",
    REIMBURSED_CATEGORY,
    "Outras receitas",
)
_FALLBACK = {CategoryKind.EXPENSE: "Outros", CategoryKind.INCOME: "Outras receitas"}

DEFAULT_CATEGORIES: tuple[DefaultCategory, ...] = tuple(
    DefaultCategory(CategoryKind.EXPENSE, name) for name in _EXPENSES
) + tuple(DefaultCategory(CategoryKind.INCOME, name) for name in _INCOMES)


def fallback_name(kind: CategoryKind) -> str:
    """Para onde vão lançamentos, regras e previsões de uma categoria apagada."""
    return _FALLBACK[kind]
