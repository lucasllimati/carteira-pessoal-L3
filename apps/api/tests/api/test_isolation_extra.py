"""Isolamento entre pessoas em rotas que ainda não tinham caso próprio (revisão 2026-12-07)."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
    ]
).encode()


def sign_up(api: TestClient, email: str) -> None:
    api.cookies.clear()
    created = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert created.status_code == 201


def test_another_person_cannot_delete_my_import(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    import_id = api.get("/imports").json()[0]["id"]
    sign_up(api, "bia@example.com")

    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 404

    api.cookies.clear()
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert [i["id"] for i in api.get("/imports").json()] == [import_id]


def test_the_reserve_goal_is_private(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    goal = {"monthly_cost": "4000.00", "months": 6}
    assert api.put("/reserve/goal/BRL", json=goal, headers=WEB).status_code == 204
    sign_up(api, "bia@example.com")

    assert api.get("/reserve").json() == []
    assert api.delete("/reserve/goal/BRL", headers=WEB).status_code == 404


def test_the_portfolio_history_does_not_mix_people(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert api.get("/portfolio/history").json() != []
    sign_up(api, "bia@example.com")

    assert api.get("/portfolio/history").json() == []
