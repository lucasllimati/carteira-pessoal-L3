"""Rotas `/portfolios`: listar, criar, renomear, tornar principal e apagar (ADR 0009)."""

import pytest
from fastapi.testclient import TestClient
from httpx import Response

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY = {
    "trade_date": "2025-03-10",
    "ticker": "ITSA4",
    "side": "buy",
    "quantity": "3000",
    "unit_price": "10.00",
    "fees": "0",
}
SELL = {**BUY, "trade_date": "2026-02-12", "side": "sell", "unit_price": "12.00"}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def create(api: TestClient, name: str = "Carteira 2") -> dict[str, object]:
    response = api.post("/portfolios", json={"name": name}, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def remove(api: TestClient, portfolio_id: object, password: str = PASSWORD) -> Response:
    return api.request(
        "DELETE", f"/portfolios/{portfolio_id}", json={"password": password}, headers=WEB
    )


def on(portfolio_id: object) -> dict[str, str]:
    return {**WEB, "x-carteira-portfolio": str(portfolio_id)}


def test_list_starts_with_the_main_portfolio(api: TestClient) -> None:
    sign_up(api)
    api.post("/trades", json=BUY, headers=WEB)
    create(api)

    body = api.get("/portfolios", headers=WEB).json()

    assert [(p["name"], p["is_main"], p["assets"]) for p in body] == [
        ("Carteira principal", True, 1),
        ("Carteira 2", False, 0),
    ]


def test_create_rename_and_delete(api: TestClient) -> None:
    sign_up(api)
    second = create(api)
    api.post("/trades", json=BUY, headers=on(second["id"]))

    renamed = api.patch(f"/portfolios/{second['id']}", json={"name": "Dividendos"}, headers=WEB)
    deleted = remove(api, second["id"])

    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Dividendos"
    assert deleted.status_code == 204
    assert [p["name"] for p in api.get("/portfolios", headers=WEB).json()] == ["Carteira principal"]
    assert api.get("/portfolio", headers=on(second["id"])).status_code == 404
    actions = [a["action"] for a in api.get("/account/activity", headers=WEB).json()]
    assert {"portfolio.created", "portfolio.renamed", "portfolio.deleted"} <= set(actions)


def test_the_main_portfolio_cannot_be_deleted(api: TestClient) -> None:
    sign_up(api)
    main = api.get("/portfolios", headers=WEB).json()[0]

    response = remove(api, main["id"])

    assert response.status_code == 409
    assert "principal" in response.json()["detail"]


def test_at_most_ten_portfolios(api: TestClient) -> None:
    sign_up(api)
    for n in range(9):
        create(api, f"Carteira {n + 2}")

    response = api.post("/portfolios", json={"name": "A 11ª"}, headers=WEB)

    assert response.status_code == 422
    assert "10" in response.json()["detail"]


def test_make_main_moves_the_tax(api: TestClient) -> None:
    sign_up(api)
    second = create(api)
    api.post("/trades", json=BUY, headers=on(second["id"]))
    api.post("/trades", json=SELL, headers=on(second["id"]))
    assert api.get("/tax/monthly", headers=WEB).json()["months"] == []

    response = api.post(f"/portfolios/{second['id']}/main", headers=WEB)

    assert response.status_code == 200
    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    assert [m["month"] for m in months] == ["2026-02"]
    mains = [p["name"] for p in api.get("/portfolios", headers=WEB).json() if p["is_main"]]
    assert mains == ["Carteira 2"]


@pytest.mark.parametrize(
    "name",
    ["", " ", "x" * 61, "Conta 12345-6", "Ag 1234 cc 98765-4", "linha\nnova"],
)
def test_invalid_names_are_refused(api: TestClient, name: str) -> None:
    sign_up(api)

    response = api.post("/portfolios", json={"name": name}, headers=WEB)

    assert response.status_code == 422


def test_names_are_trimmed(api: TestClient) -> None:
    sign_up(api)

    created = create(api, "  Dividendos  ")

    assert created["name"] == "Dividendos"


def test_portfolios_are_isolated(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_second = create(api)["id"]
    ana_main = api.get("/portfolios", headers=WEB).json()[0]["id"]
    sign_up(api, "bia@example.com")

    listed = [p["id"] for p in api.get("/portfolios", headers=WEB).json()]
    renamed = api.patch(f"/portfolios/{ana_second}", json={"name": "Minha"}, headers=WEB)
    made_main = api.post(f"/portfolios/{ana_second}/main", headers=WEB)
    deleted = remove(api, ana_second)

    assert ana_second not in listed
    assert ana_main not in listed
    assert (renamed.status_code, made_main.status_code, deleted.status_code) == (404, 404, 404)
    # O 404 das rotas /portfolios/{id} não é o da carteira ativa: a web não volta para a
    # principal por causa dele.
    assert "code" not in renamed.json()


def test_portfolio_routes_need_login_and_the_web_header(api: TestClient) -> None:
    api.cookies.clear()
    assert api.get("/portfolios", headers=WEB).status_code == 401
    sign_up(api)
    assert api.post("/portfolios", json={"name": "X"}).status_code == 403


def test_deleting_needs_the_password(api: TestClient) -> None:
    sign_up(api)
    second = create(api)
    api.post("/trades", json=BUY, headers=on(second["id"]))

    wrong = remove(api, second["id"], password="senha errada qualquer")
    missing = api.request("DELETE", f"/portfolios/{second['id']}", headers=WEB)

    assert wrong.status_code == 403
    assert missing.status_code == 422
    assert [p["name"] for p in api.get("/portfolios", headers=WEB).json()] == [
        "Carteira principal",
        "Carteira 2",
    ]


def test_names_are_unique_per_person(api: TestClient) -> None:
    sign_up(api)
    create(api, "Dividendos")

    same = api.post("/portfolios", json={"name": "  dividendos "}, headers=WEB)
    main_name = api.post("/portfolios", json={"name": "Carteira Principal"}, headers=WEB)

    assert same.status_code == 422
    assert "Já existe" in same.json()["detail"]
    assert main_name.status_code == 422


def test_fixed_income_counts_as_an_asset(api: TestClient) -> None:
    sign_up(api)
    second = create(api)
    holding = {
        "name": "CDB Banco Exemplo",
        "asset_class": "renda_fixa",
        "currency": "BRL",
        "first_entry": {"entry_date": "2026-01-05", "kind": "deposit", "amount": "1000.00"},
    }
    assert api.post("/holdings", json=holding, headers=on(second["id"])).status_code == 201

    counts = {p["name"]: p["assets"] for p in api.get("/portfolios", headers=WEB).json()}

    assert counts == {"Carteira principal": 0, "Carteira 2": 1}
