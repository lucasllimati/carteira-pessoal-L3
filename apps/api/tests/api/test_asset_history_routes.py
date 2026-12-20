"""`GET /portfolio/assets/{ticker}/history`: tudo do ativo com a posição depois de cada passo."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/portfolio/assets/{}/history"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def buy(api: TestClient, day: str, quantity: str, price: str, ticker: str = "ABCB4") -> str:
    body = {
        "trade_date": day,
        "ticker": ticker,
        "side": "buy",
        "quantity": quantity,
        "unit_price": price,
        "fees": "0",
        "currency": "BRL",
    }
    response = api.post("/trades", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def history(api: TestClient, ticker: str = "ABCB4") -> list[dict[str, Any]]:
    response = api.get(URL.format(ticker), headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_history_has_each_trade_with_the_position_after_it(api: TestClient) -> None:
    sign_up(api)
    first = buy(api, "2022-05-30", "3", "16.60")
    buy(api, "2022-06-06", "50", "16.10")
    buy(api, "2026-01-05", "1", "10.00", ticker="ITSA4")

    rows = history(api)

    first_row = rows[0]
    assert (first_row["id"], first_row["kind"], first_row["source"]) == (first, "buy", "manual")
    assert [r["held"] for r in rows] == ["3", "53"]
    assert rows[1]["average"].startswith("16.12")


def test_income_shows_the_paid_and_the_held_quantity(api: TestClient) -> None:
    sign_up(api)
    buy(api, "2022-06-06", "58", "16.10")
    buy(api, "2022-07-06", "10", "15.25")
    income = {
        "pay_date": "2022-07-13",
        "ex_date": "2022-06-30",
        "ticker": "ABCB4",
        "kind": "jcp",
        "amount": "20.30",
        "quantity": "58",
    }
    assert api.post("/income", json=income, headers=WEB).status_code == 201

    estimated = {"pay_date": "2022-08-15", "ticker": "ABCB4", "kind": "dividendo", "amount": "5"}
    assert api.post("/income", json=estimated, headers=WEB).status_code == 201

    paid, without = [r for r in history(api) if r["kind"] == "income"]

    assert (paid["quantity"], paid["held"], paid["held_on"]) == ("58", "58", "2022-06-30")
    assert (paid["amount"], paid["income_kind"]) == ("20.30", "jcp")
    assert (without["quantity"], without["held"], without["held_on"]) == (None, "68", "2022-08-15")


def test_an_asset_without_anything_here_is_404(api: TestClient) -> None:
    sign_up(api)

    assert api.get(URL.format("ABCB4"), headers=WEB).status_code == 404


def test_an_invalid_code_is_refused(api: TestClient) -> None:
    sign_up(api)

    response = api.get(URL.format("não vale"), headers=WEB)

    assert response.status_code == 422
    assert "Código do ativo inválido" in response.json()["detail"]


def test_someone_else_asset_is_404(api: TestClient) -> None:
    sign_up(api, "bia@example.com")
    buy(api, "2022-05-30", "3", "16.60")
    sign_up(api)

    assert api.get(URL.format("ABCB4"), headers=WEB).status_code == 404


def test_another_portfolio_of_the_same_person_stays_out(api: TestClient) -> None:
    sign_up(api)
    buy(api, "2022-05-30", "3", "16.60")
    response = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB)
    assert response.status_code == 201, response.text
    second = {**WEB, "x-carteira-portfolio": str(response.json()["id"])}

    assert api.get(URL.format("ABCB4"), headers=second).status_code == 404
    assert [r["held"] for r in history(api)] == ["3"]


def test_someone_else_portfolio_in_the_header_is_404(api: TestClient) -> None:
    sign_up(api, "bia@example.com")
    buy(api, "2022-05-30", "3", "16.60")
    [theirs] = api.get("/portfolios", headers=WEB).json()
    sign_up(api)
    buy(api, "2022-05-30", "3", "16.60")

    other = {**WEB, "x-carteira-portfolio": str(theirs["id"])}
    assert api.get(URL.format("ABCB4"), headers=other).status_code == 404


def test_needs_login(api: TestClient) -> None:
    api.cookies.clear()

    assert api.get(URL.format("ABCB4"), headers=WEB).status_code == 401
