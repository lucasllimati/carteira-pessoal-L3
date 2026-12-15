"""`POST /tax/simulate-sale`: simula a venda de hoje sem gravar nada (banco real)."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/03/2025;ITSA4;compra;3000;10,00;0;BRL",
        "20/03/2025;VOO;compra;2;500,00;0;USD",
    ]
).encode()
SALE = {"ticker": "ITSA4", "quantity": "2500", "unit_price": "12.00", "fees": "10.00"}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def import_buys(api: TestClient, headers: dict[str, str] = WEB) -> None:
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=headers)
    assert response.status_code == 201


def test_needs_login_and_the_web_header(api: TestClient) -> None:
    assert api.post("/tax/simulate-sale", json=SALE, headers=WEB).status_code == 401
    sign_up(api)
    assert api.post("/tax/simulate-sale", json=SALE).status_code == 403


def test_shows_result_and_tax_and_saves_nothing(api: TestClient) -> None:
    sign_up(api)
    import_buys(api)
    trades = api.get("/trades").json()

    response = api.post("/tax/simulate-sale", json=SALE, headers=WEB)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["profit"] == "4990.00"
    assert body["cost_basis"] == "25000.00"
    assert body["quantity_left"] == "500"
    assert body["tax"]["extra_tax"] == "748.50"
    assert body["tax"]["net_after_tax"] == "29241.50"
    assert body["tax"]["darf"] == "747.00"  # menos o IRRF de 1,50
    assert body["tax"]["stock_exempt"] is False
    assert body["disclaimer"] == "Confira com um contador; regras podem mudar."
    assert api.get("/trades").json() == trades
    assert api.get("/tax/monthly", headers=WEB).json()["months"] == []


def test_foreign_asset_has_the_reason_instead_of_the_tax(api: TestClient) -> None:
    sign_up(api)
    import_buys(api)
    sale = {"ticker": "voo", "quantity": "1", "unit_price": "600", "currency": "USD"}

    body = api.post("/tax/simulate-sale", json=sale, headers=WEB).json()

    assert body["ticker"] == "VOO"
    assert body["profit"] == "100.00"
    assert body["tax"] is None
    assert "Lei 14.754/2023" in body["tax_note"]


def test_second_portfolio_has_only_the_result(api: TestClient) -> None:
    sign_up(api)
    created = api.post("/portfolios", json={"name": "Teste"}, headers=WEB)
    assert created.status_code == 201
    second = {**WEB, "x-carteira-portfolio": created.json()["id"]}
    import_buys(api, second)

    body = api.post("/tax/simulate-sale", json=SALE, headers=second).json()

    assert body["profit"] == "4990.00"
    assert body["tax"] is None
    assert "carteira principal" in body["tax_note"]
    assert api.post("/tax/simulate-sale", json=SALE, headers=WEB).status_code == 422


def test_another_persons_asset_looks_like_no_position(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_buys(api)
    portfolio = api.get("/portfolios", headers=WEB).json()[0]["id"]

    sign_up(api, "bia@example.com")
    mine = api.post("/tax/simulate-sale", json=SALE, headers=WEB)
    theirs = api.post(
        "/tax/simulate-sale", json=SALE, headers={**WEB, "x-carteira-portfolio": portfolio}
    )

    assert mine.status_code == 422
    assert mine.json()["detail"] == "Venda de ITSA4 maior que a posição em carteira."
    assert theirs.status_code == 404


@pytest.mark.parametrize(
    "change",
    [
        {"quantity": "0"},
        {"quantity": "3001"},
        {"unit_price": "0"},
        {"unit_price": "1e30"},
        {"fees": "-1"},
        {"ticker": "ITSA4 X"},
        {"currency": "USD"},
        {"user_id": "x"},
    ],
)
def test_bad_input_is_refused(api: TestClient, change: dict[str, str]) -> None:
    sign_up(api)
    import_buys(api)

    assert api.post("/tax/simulate-sale", json=SALE | change, headers=WEB).status_code == 422
