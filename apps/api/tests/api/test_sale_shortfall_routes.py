"""Venda maior que a posição lançada assim mesmo, para corrigir depois, e a compra e venda
de um ativo do exterior no mesmo dia."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY: dict[str, object] = {
    "trade_date": "2026-01-12",
    "ticker": "VOO",
    "side": "buy",
    "quantity": "2",
    "unit_price": "100.00",
    "currency": "USD",
}
SALE = {**BUY, "trade_date": "2026-03-02", "side": "sell", "quantity": "3", "unit_price": "120"}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def post(api: TestClient, body: dict[str, object], **changes: object) -> str:
    response = api.post("/trades", json={**body, **changes}, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def shortfalls(api: TestClient) -> list[dict[str, object]]:
    items = api.get("/portfolio/issues", headers=WEB).json()["items"]
    return [item for item in items if item["kind"] == "sale_shortfall"]


def test_the_sale_is_refused_first_and_saved_only_when_the_person_insists(api: TestClient) -> None:
    sign_up(api)
    post(api, BUY)

    refused = api.post("/trades", json=SALE, headers=WEB)
    assert refused.status_code == 422
    assert refused.json()["detail"] == "Venda de VOO maior que a posição em carteira."
    assert len(api.get("/trades").json()) == 1

    sale_id = post(api, SALE, accept_shortfall=True)

    saved = {item["id"]: item for item in api.get("/trades").json()}
    assert saved[sale_id]["accepts_shortfall"] is True
    assert [item["accepts_shortfall"] for item in saved.values()].count(True) == 1
    [issue] = shortfalls(api)
    assert (issue["ticker"], issue["trade_id"]) == ("VOO", sale_id)
    assert (issue["quantity"], issue["held"], issue["trade_date"]) == ("3", "2", "2026-03-02")
    assert issue["fingerprint"] is None  # não se confirma: some quando a compra entra
    body = api.get("/portfolio").json()
    assert body["positions"] == []
    [sale] = body["realized"]
    assert (sale["cost_basis"], sale["cost_pending"]) == ("200.00", True)

    post(api, BUY, trade_date="2026-02-02", quantity="1", unit_price="110")

    assert shortfalls(api) == []
    [sale] = api.get("/portfolio").json()["realized"]
    assert (sale["cost_basis"], sale["profit"], sale["cost_pending"]) == ("310.00", "50.00", False)


def test_editing_an_accepted_sale_keeps_it_accepted(api: TestClient) -> None:
    sign_up(api)
    post(api, BUY)
    sale_id = post(api, SALE, accept_shortfall=True)

    edited = {**SALE, "quantity": "4"}
    assert api.put(f"/trades/{sale_id}", json=edited, headers=WEB).status_code == 200
    assert [issue["quantity"] for issue in shortfalls(api)] == ["4"]

    # Virou compra: a marca sai (só venda pode ter).
    as_buy = {**edited, "side": "buy"}
    assert api.put(f"/trades/{sale_id}", json=as_buy, headers=WEB).status_code == 200
    saved = {item["id"]: item for item in api.get("/trades").json()}
    assert saved[sale_id]["accepts_shortfall"] is False


def test_the_choice_does_not_follow_the_sale_to_another_asset(api: TestClient) -> None:
    sign_up(api)
    post(api, BUY)
    sale_id = post(api, SALE, accept_shortfall=True)
    other = {**SALE, "ticker": "IVV"}

    refused = api.put(f"/trades/{sale_id}", json=other, headers=WEB)

    assert refused.status_code == 422
    assert refused.json()["detail"] == "Venda de IVV maior que a posição em carteira."
    insisted = {**other, "accept_shortfall": True}
    assert api.put(f"/trades/{sale_id}", json=insisted, headers=WEB).status_code == 200
    assert [issue["ticker"] for issue in shortfalls(api)] == ["IVV"]


def test_the_choice_stays_when_the_missing_purchase_leaves_again(api: TestClient) -> None:
    """Desfazer a compra volta ao estado que a pessoa já tinha aceitado, com o aviso."""
    sign_up(api)
    post(api, BUY)
    post(api, SALE, accept_shortfall=True)
    missing = post(api, BUY, trade_date="2026-02-02", quantity="1", unit_price="110")
    assert shortfalls(api) == []

    assert api.delete(f"/trades/{missing}", headers=WEB).status_code == 204

    assert [issue["held"] for issue in shortfalls(api)] == ["2"]


def test_a_sale_that_fits_is_never_marked(api: TestClient) -> None:
    sign_up(api)
    post(api, BUY)

    sale_id = post(api, SALE, quantity="1", accept_shortfall=True)

    saved = {item["id"]: item for item in api.get("/trades").json()}
    assert saved[sale_id]["accepts_shortfall"] is False
    assert shortfalls(api) == []


def test_only_the_later_sale_that_no_longer_fits_is_marked(api: TestClient) -> None:
    """Uma venda antiga lançada depois faz a mais nova passar da posição: a marca vai nela."""
    sign_up(api)
    post(api, BUY)
    later = post(api, SALE, quantity="2")

    earlier = post(api, SALE, trade_date="2026-02-02", quantity="1", accept_shortfall=True)

    saved = {item["id"]: item for item in api.get("/trades").json()}
    assert (saved[later]["accepts_shortfall"], saved[earlier]["accepts_shortfall"]) == (True, False)
    [issue] = shortfalls(api)
    assert (issue["trade_id"], issue["held"]) == (later, "1")


def test_accepting_never_touches_another_person(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    post(api, BUY)
    post(api, SALE, accept_shortfall=True)

    sign_up(api, "bia@example.com")
    post(api, BUY)

    assert shortfalls(api) == []
    assert api.post("/trades", json=SALE, headers=WEB).status_code == 422


def test_an_import_never_accepts_a_sale_by_itself(api: TestClient) -> None:
    sign_up(api)
    content = b"data;ticker;operacao;quantidade;preco\n02/03/2026;VOO;venda;3;120\n"

    response = api.post("/imports", files={"file": ("c.csv", content, "text/csv")}, headers=WEB)

    assert response.status_code == 422
    assert api.get("/trades").json() == []


def test_a_foreign_asset_is_bought_and_sold_on_the_same_day(api: TestClient) -> None:
    sign_up(api)
    post(api, BUY)

    post(api, BUY, side="sell", quantity="1", unit_price="130")

    body = api.get("/portfolio").json()
    [sale] = body["realized"]
    assert (sale["profit"], sale["day_trade"]) == ("30.00", False)
    [position] = body["positions"]
    assert (position["quantity"], position["total_cost"]) == ("1", "100.00")
