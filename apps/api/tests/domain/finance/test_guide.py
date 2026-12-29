"""Quando usar cada categoria: nenhuma sem texto, e o arquivo igual ao que a tela mostra."""

from pathlib import Path

from carteira.domain.finance.broker_credits import (
    INCOME_CATEGORY,
    LENDING_SUBCATEGORY,
    REIMBURSED_SUBCATEGORY,
    SUBCATEGORY,
)
from carteira.domain.finance.categories import DEFAULT_CATEGORIES, CategoryKind
from carteira.domain.finance.guide import GUIDE, category_help, subcategory_help
from carteira.domain.finance.starter import STARTERS

DOC = Path(__file__).parents[5] / "docs" / "categorias.md"


def test_every_category_and_subcategory_says_when_to_use_it() -> None:
    wanted = {(c.kind, c.name) for c in DEFAULT_CATEGORIES} | {
        (s.kind, s.category) for s in STARTERS
    }
    assert {(kind, name) for kind, groups in GUIDE.items() for name in groups} == wanted
    subs = {(s.kind, s.category, s.name) for s in STARTERS}
    assert {
        (kind, name, sub)
        for kind, groups in GUIDE.items()
        for name, found in groups.items()
        for sub in found.subcategories
    } == subs


def test_what_the_app_creates_by_itself_is_explained() -> None:
    for name in (*SUBCATEGORY.values(), LENDING_SUBCATEGORY, REIMBURSED_SUBCATEGORY):
        assert subcategory_help(CategoryKind.INCOME, INCOME_CATEGORY, name)


def test_the_name_the_person_created_has_no_text() -> None:
    assert category_help(CategoryKind.EXPENSE, "mercado")
    assert category_help(CategoryKind.EXPENSE, "Coleção de selos") is None


def test_the_document_says_the_same_as_the_screen() -> None:
    text = DOC.read_text(encoding="utf-8")
    for groups in GUIDE.values():
        for name, found in groups.items():
            assert f"### {name}\n\n{found.use}\n" in text, name
            for sub, use in found.subcategories.items():
                assert f"- **{sub}:** {use}\n" in text, (name, sub)
