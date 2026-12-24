"""Grupos do orçamento por % da receita do mês (estilo AUVP): meta, gasto e isolamento."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/finance/budget-groups"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200


def account(api: TestClient) -> str:
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-10-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def post(api: TestClient, account_id: str, day: str, amount: str, category: str) -> None:
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": "Item"}
    tx = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    api.patch(f"/finance/transactions/{tx}", json={"category_id": category}, headers=WEB)


def group(api: TestClient, name: str, percent: str, cats: list[str]) -> Any:
    body = {"name": name, "percent": percent, "category_ids": cats}
    return api.post(URL, json=body, headers=WEB)


def month(api: TestClient, value: str = "2026-11") -> Any:
    response = api.get(URL, params={"month": value}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()


def test_each_group_gets_its_share_of_the_month_income(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    post(api, bank, "2026-11-05", "6000.00", names["Salário"])
    post(api, bank, "2026-11-06", "-2000.00", names["Moradia"])
    post(api, bank, "2026-11-07", "-900.00", names["Mercado"])
    post(api, bank, "2026-11-08", "-80.00", names["Lazer"])
    created = group(api, "Custos fixos", "50", [names["Moradia"], names["Mercado"]])
    assert created.status_code == 201, created.text

    view = month(api)

    assert (view["income"], view["allocated"], view["ungrouped"]) == ("6000.00", "50.00", "80.00")
    (fixed,) = view["groups"]
    assert (fixed["name"], fixed["target"], fixed["spent"], fixed["remaining"]) == (
        "Custos fixos",
        "3000.00",
        "2900.00",
        "100.00",
    )
    assert (fixed["pct_used"], fixed["status"]) == ("96.7", "warn")
    assert sorted(fixed["category_ids"]) == sorted([names["Moradia"], names["Mercado"]])
    assert month(api, "2026-12")["groups"][0]["target"] is None


def test_a_category_moves_to_the_last_group_it_was_put_in(api: TestClient) -> None:
    sign_up(api)
    account(api)
    names = categories(api)
    first = group(api, "Casa", "30", [names["Mercado"]]).json()["id"]
    second = group(api, "Comida", "20", []).json()["id"]

    body = {"name": "Comida", "percent": "25.5", "category_ids": [names["Mercado"]]}
    assert api.put(f"{URL}/{second}", json=body, headers=WEB).status_code == 204

    groups = {g["id"]: g for g in month(api)["groups"]}
    assert groups[first]["category_ids"] == []
    assert (groups[second]["percent"], groups[second]["category_ids"]) == (
        "25.50",
        [names["Mercado"]],
    )


def test_bad_groups_are_refused(api: TestClient) -> None:
    sign_up(api)
    account(api)
    names = categories(api)

    assert group(api, "A", "0", []).status_code == 422
    assert group(api, "A", "100.01", []).status_code == 422
    assert group(api, "A", "10.001", []).status_code == 422
    assert group(api, "", "10", []).status_code == 422
    assert group(api, "Renda", "10", [names["Salário"]]).status_code == 422
    assert group(api, "Casa", "10", []).status_code == 201
    assert group(api, "casa", "10", []).status_code == 409


def test_deleting_a_group_frees_its_categories(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    post(api, bank, "2026-11-06", "-50.00", names["Mercado"])
    made = group(api, "Casa", "30", [names["Mercado"]]).json()["id"]

    assert api.delete(f"{URL}/{made}", headers=WEB).status_code == 204

    view = month(api)
    assert (view["groups"], view["ungrouped"]) == ([], "50.00")
    assert group(api, "Casa", "30", [names["Mercado"]]).status_code == 201


def test_another_person_cannot_see_or_touch_my_groups(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    account(api)
    ana_market = categories(api)["Mercado"]
    mine = group(api, "Casa", "30", [ana_market]).json()["id"]
    sign_up(api, "bia@example.com")
    account(api)
    body = {"name": "Minha", "percent": "10", "category_ids": []}

    assert month(api)["groups"] == []
    assert api.put(f"{URL}/{mine}", json=body, headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{mine}", headers=WEB).status_code == 404
    assert group(api, "Dela", "10", [ana_market]).status_code == 404
    own = group(api, "Dela", "10", []).json()["id"]
    put_ana_category = {"name": "Dela", "percent": "10", "category_ids": [ana_market]}
    assert api.put(f"{URL}/{own}", json=put_ana_category, headers=WEB).status_code == 404

    sign_in(api, "ana@example.com")
    (casa,) = month(api)["groups"]
    assert (casa["name"], casa["percent"], casa["category_ids"]) == ("Casa", "30.00", [ana_market])


def test_the_routes_need_session_and_web_header(api: TestClient) -> None:
    assert api.get(URL, params={"month": "2026-11"}, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(URL, params={"month": "2026-11"}).status_code == 403
    assert api.post(URL, json={"name": "A", "percent": "1"}).status_code == 403


def test_the_export_carries_the_groups(api: TestClient) -> None:
    sign_up(api)
    account(api)
    market = categories(api)["Mercado"]
    group(api, "Casa", "30", [market])

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 47
    assert body["finance"]["budget_groups"] == [
        {"name": "Casa", "percent": "30.00", "category_ids": [market]}
    ]


def test_the_number_of_groups_and_of_categories_per_group_is_capped(api: TestClient) -> None:
    sign_up(api)
    account(api)

    for number in range(20):
        assert group(api, f"Grupo {number}", "1", []).status_code == 201
    over = group(api, "Grupo 20", "1", [])
    assert over.status_code == 422, over.text
    assert "Limite de 20 grupos do orçamento" in over.text
    assert len(month(api)["groups"]) == 20

    too_many = [str(uuid.uuid4()) for _ in range(201)]
    assert group(api, "Muitas", "1", too_many).status_code == 422


def test_the_export_carries_a_group_made_before_opening_finance(api: TestClient) -> None:
    sign_up(api)  # sem conta nem categorias: o grupo vai só pela API, vazio

    assert group(api, "Casa", "30", []).status_code == 201
    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["finance"]["budget_groups"] == [
        {"name": "Casa", "percent": "30.00", "category_ids": []}
    ]
