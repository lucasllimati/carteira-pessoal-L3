"""Para que serve um gasto: a natureza vem da categoria, e a subcategoria pode trocar.

As padrão são só o ponto de partida; a pessoa muda em Configurar, Regras e categorias."""

from enum import StrEnum

from carteira.domain.finance.categories import OWED_CATEGORY


class Nature(StrEnum):
    ESSENTIAL = "essential"  # moradia, mercado, saúde
    LIFESTYLE = "lifestyle"  # lazer, compras, viagem
    GROWTH = "growth"  # estudo e carreira
    GIVING = "giving"  # presentes e doações
    FEES = "fees"  # impostos, juros e tarifas
    OWED = "owed"  # pago por outra pessoa


_DEFAULTS = {
    Nature.ESSENTIAL: (
        "Moradia",
        "Contas da casa",
        "Mercado",
        "Transporte",
        "Saúde",
        "Cuidados pessoais",
        "Pets",
        "Seguros",
    ),
    Nature.LIFESTYLE: ("Alimentação", "Lazer", "Compras", "Assinaturas", "Viagem"),
    Nature.GROWTH: ("Educação",),
    Nature.GIVING: ("Presentes e doações",),
    Nature.FEES: ("Impostos e taxas",),
    Nature.OWED: (OWED_CATEGORY,),
}
_BY_NAME = {name: nature for nature, names in _DEFAULTS.items() for name in names}


def default_nature(category: str) -> Nature | None:
    """A de uma categoria padrão de gasto, pelo nome."""
    return _BY_NAME.get(category)
