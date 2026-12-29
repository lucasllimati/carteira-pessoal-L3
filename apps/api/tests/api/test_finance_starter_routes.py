"""Subcategorias prontas: criar o que a pessoa escolhe e preencher só o que está em branco."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_entries_routes import base, create, read, subcategory
from test_finance_reconciliation_routes import WEB, category, sign_up

from carteira.api.deps import today

pytestmark = pytest.mark.integration

URL = "/finance/starter"
HAIR = {"kind": "expense", "category": "Cuidados pessoais", "name": "Cabeleireiro e barbeiro"}
GYM = {"kind": "expense", "category": "Cuidados pessoais", "name": "Academia e esporte"}
SCHOOL = {"kind": "expense", "category": "Filhos", "name": "Escola e creche"}


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 12, 27)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def post(api: TestClient, *items: dict[str, str], fill: bool = False) -> Any:
    return api.post(URL, json={"items": list(items), "fill": fill}, headers=WEB)


def owned(api: TestClient) -> list[str]:
    return [item["name"] for item in api.get(URL, headers=WEB).json() if item["owned"]]


def test_creates_only_the_chosen_ones_and_never_twice(api: TestClient) -> None:
    sign_up(api)
    assert owned(api) == []
    assert post(api, HAIR, GYM, HAIR).json() == {"created": 2, "filled": 0}
    assert owned(api) == ["Cabeleireiro e barbeiro", "Academia e esporte"]
    assert post(api, HAIR).json() == {"created": 0, "filled": 0}
    gym = next(
        s
        for s in api.get("/finance/subcategories", headers=WEB).json()
        if s["name"] == "Academia e esporte"
    )
    assert gym["is_fixed"] is True


def test_a_new_category_comes_with_its_subcategory(api: TestClient) -> None:
    sign_up(api)
    [item] = [i for i in api.get(URL, headers=WEB).json() if i["name"] == SCHOOL["name"]]
    assert item["has_category"] is False
    assert post(api, SCHOOL).json()["created"] == 1
    [made] = [
        c for c in api.get("/finance/categories", headers=WEB).json() if c["name"] == "Filhos"
    ]
    assert made["nature"] == "essential"


def test_borrowed_money_and_the_broker_never_count_in_the_totals(api: TestClient) -> None:
    sign_up(api)
    loan = {"kind": "income", "category": "Dinheiro emprestado", "name": "De uma pessoa"}
    rights = {"kind": "expense", "category": "Movimento da corretora", "name": "Subscrição"}
    assert post(api, loan, rights).json()["created"] == 2
    made = {
        c["name"]: c
        for c in api.get("/finance/categories", headers=WEB).json()
        if c["name"] in {loan["category"], rights["category"]}
    }
    assert [c["neutral"] for c in made.values()] == [True, True]
    assert made["Dinheiro emprestado"]["help"].startswith("Dinheiro que você pegou")
    [sub] = [
        s
        for s in api.get("/finance/subcategories", headers=WEB).json()
        if s["name"] == "Subscrição"
    ]
    assert "é investimento" in sub["help"]


def test_what_the_person_wrote_with_another_case_is_the_same(api: TestClient) -> None:
    sign_up(api)
    subcategory(api, "Cuidados pessoais", "CABELEIREIRO E BARBEIRO")
    assert post(api, HAIR).json()["created"] == 0


def test_a_name_outside_the_list_is_refused(api: TestClient) -> None:
    sign_up(api)
    assert post(api, {**HAIR, "name": "Inventada"}).status_code == 404


def test_fills_only_the_blank_ones_of_the_same_category(api: TestClient) -> None:
    account = sign_up(api)
    care = category(api, "Cuidados pessoais")
    mine = subcategory(api, "Cuidados pessoais", "Meu jeito")
    blank = create(api, {"base": base(account, "-50.00", "BARBEARIA DO ZE"), "category_id": care})
    chosen = create(
        api,
        {
            "base": base(account, "-51.00", "BARBEARIA SUL"),
            "category_id": care,
            "subcategory_id": mine,
        },
    )
    other = create(
        api,
        {"base": base(account, "-52.00", "BARBEARIA LESTE"), "category_id": category(api, "Lazer")},
    )
    old = create(
        api, {"base": base(account, "-53.00", "BARBEARIA VELHA", "2024-11-30"), "category_id": care}
    )

    assert post(api, HAIR, fill=True).json() == {"created": 1, "filled": 1}

    subs = {s["id"]: s["name"] for s in api.get("/finance/subcategories", headers=WEB).json()}
    found = [
        subs.get(read(api, key)["transaction"]["subcategory_id"])
        for key in (blank, chosen, other, old)
    ]
    assert found == ["Cabeleireiro e barbeiro", "Meu jeito", None, None]
    assert post(api, fill=True).json() == {"created": 0, "filled": 0}


def test_accepting_a_guess_also_brings_the_subcategory(api: TestClient) -> None:
    account = sign_up(api)
    post(api, HAIR)
    entry = create(api, {"base": base(account, "-50.00", "BARBEARIA DO ZE")})
    guess = {"transaction_id": entry, "kind": "expense", "name": "Cuidados pessoais"}
    done = api.post("/finance/reconciliation/guesses", json={"items": [guess]}, headers=WEB)
    assert done.status_code in {200, 204}, done.text
    assert read(api, entry)["transaction"]["subcategory_id"] is not None


def test_another_person_does_not_get_nor_change_mine(api: TestClient) -> None:
    account = sign_up(api)
    care = category(api, "Cuidados pessoais")
    entry = create(api, {"base": base(account, "-50.00", "BARBEARIA DO ZE"), "category_id": care})
    cookies = dict(api.cookies)
    sign_up(api, "bia@example.com")
    assert post(api, HAIR, fill=True).json() == {"created": 1, "filled": 0}
    api.cookies.clear()
    api.cookies.update(cookies)
    assert owned(api) == []
    assert read(api, entry)["transaction"]["subcategory_id"] is None
