"""`POST /tax/loss-use`: posições no negativo e o efeito no imposto (banco real)."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/03/2025;ITSA4;compra;100;10,00;0;BRL",
        "10/03/2025;PETR4;compra;10;30,00;0;BRL",
    ]
).encode()
BODY = {
    "prices": [
        {"ticker": "itsa4", "unit_price": "8.00"},
        {"ticker": "PETR4", "unit_price": "40.00"},
    ]
}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def import_buys(api: TestClient) -> None:
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert response.status_code == 201


def test_needs_login_and_the_web_header(api: TestClient) -> None:
    assert api.post("/tax/loss-use", json=BODY, headers=WEB).status_code == 401
    sign_up(api)
    assert api.post("/tax/loss-use", json=BODY).status_code == 403


def test_lists_only_the_losing_position_and_saves_nothing(api: TestClient) -> None:
    sign_up(api)
    import_buys(api)
    trades = api.get("/trades").json()

    response = api.post("/tax/loss-use", json=BODY, headers=WEB)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    [item] = response.json()["items"]
    assert (item["ticker"], item["pool"], item["loss"]) == ("ITSA4", "comum", "200.00")
    assert item["tax"]["extra_tax"] == "0.00"
    assert item["tax"]["loss_changes"] == [{"pool": "comum", "change": "200.00"}]
    assert response.json()["disclaimer"] == "Confira com um contador; regras podem mudar."
    assert api.get("/trades").json() == trades


def test_another_person_sees_nothing_of_mine(api: TestClient) -> None:
    sign_up(api)
    import_buys(api)
    sign_up(api, "bia@example.com")

    assert api.post("/tax/loss-use", json=BODY, headers=WEB).json()["items"] == []


@pytest.mark.parametrize(
    "body",
    [
        {"prices": []},
        {"prices": [{"ticker": "ITSA4", "unit_price": "0"}]},
        {"prices": [{"ticker": "ITSA4", "unit_price": "1"}] * 61},
        {**BODY, "user_id": "x"},
    ],
)
def test_bad_input_is_refused(api: TestClient, body: dict[str, object]) -> None:
    sign_up(api)

    assert api.post("/tax/loss-use", json=body, headers=WEB).status_code == 422
