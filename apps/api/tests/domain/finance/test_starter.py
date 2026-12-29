"""Subcategorias prontas: a lista e o reconhecimento por palavra."""

from collections import Counter

import pytest

from carteira.domain.finance.categories import DEFAULT_CATEGORIES, CategoryKind
from carteira.domain.finance.starter import STARTERS, by_words

_NEW = {
    "Filhos",
    "Dívidas e empréstimos",
    "Trabalho",
    "Aposentadoria e pensão",
    "Custos de investimentos",
    "Movimento da corretora",
    "Dinheiro emprestado",
}


def test_names_fit_the_column_and_do_not_repeat() -> None:
    keys = Counter((item.kind, item.category, item.name.casefold()) for item in STARTERS)
    assert max(keys.values()) == 1
    assert all(1 <= len(item.name) <= 40 for item in STARTERS)


def test_every_category_is_a_default_one_or_a_known_new_one() -> None:
    default = {(item.kind, item.name) for item in DEFAULT_CATEGORIES}
    loose = {item.category for item in STARTERS if (item.kind, item.category) not in default}
    assert loose == _NEW


@pytest.mark.parametrize(
    ("category", "text", "expected"),
    [
        ("Cuidados pessoais", "PIX ENVIADO - BARBEARIA DO ZE - BANCO X", "Cabeleireiro e barbeiro"),
        ("Cuidados pessoais", "CABELEIREIROS SILVA", "Cabeleireiro e barbeiro"),
        ("Cuidados pessoais", "SMART FIT", "Academia e esporte"),
        ("Alimentação", "IFOOD RESTAURANTE BOM", "Delivery"),
        ("Alimentação", "BARATO LANCHES", None),
        ("Transporte", "AUTO POSTO SHELL", "Combustível"),
        ("Mercado", "ASSAI ATACADISTA", "Atacado"),
        ("Impostos e taxas", "IPVA 2026", "IPVA e licenciamento"),
        ("Lazer", "SMART FIT", None),
        ("Lazer", "FULANO DE TAL", None),
    ],
)
def test_the_word_only_counts_inside_its_category(
    category: str, text: str, expected: str | None
) -> None:
    assert by_words(CategoryKind.EXPENSE, category, text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("RENDIMENTOS DE CLIENTES HGLG11 S/ 160", "Rendimentos de FII"),
        ("DIVIDENDOS DE CLIENTES ITSA4", "Dividendos"),
        ("JUROS S/ CAPITAL DE CLIENTES ITSA4", "JCP"),
        ("TAXA DE REMUNERACAO BTC ITSA", "Aluguel de ações"),
        ("RENDIMENTO DA CONTA", "Conta e caixinha"),
        ("JUROS TESOURO SELIC", "Renda fixa e Tesouro"),
    ],
)
def test_each_investment_income_has_its_own_place(text: str, expected: str) -> None:
    assert by_words(CategoryKind.INCOME, "Rendimentos", text) == expected
