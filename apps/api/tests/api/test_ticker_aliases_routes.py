"""Troca de código (de-para), ADR 0013: TRPL4 → ISAE4 junta o histórico, 1 para 1."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
FIRST = "\n".join(
    [
        HEADER,
        "05/01/2025;TRPL4;compra;100;25,00;0",
        "10/03/2026;ISAE4;compra;50;28,00;0",
    ]
).encode()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, name: str = "lancamentos.csv") -> dict[str, object]:
    response = api.post("/imports", files={"file": (name, content, "text/csv")}, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def positions(api: TestClient) -> dict[str, str]:
    body = api.get("/portfolio", headers=WEB).json()
    return {p["ticker"]: p["quantity"] for p in body["positions"]}


def rename(api: TestClient, old: str = "TRPL4", new: str = "ISAE4") -> dict[str, object]:
    response = api.put("/assets/aliases", json={"old": old, "new": new}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_old_code_joins_the_new_one(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}

    result = rename(api)

    assert result == {"old": "TRPL4", "new": "ISAE4", "rows": 1}
    assert positions(api) == {"ISAE4": "150"}
    assert api.get("/assets/aliases", headers=WEB).json() == [{"old": "TRPL4", "new": "ISAE4"}]


def test_an_old_statement_imported_again_does_not_duplicate(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    again = "\n".join(
        [HEADER, "05/01/2025;TRPL4;compra;100;25,00;0", "02/06/2025;TRPL4;compra;10;26,00;0"]
    ).encode()

    result = send(api, again, "outro.csv")

    assert result["inserted"] == 1  # só a linha nova; a antiga já estava (pela chave original)
    assert positions(api) == {"ISAE4": "160"}


def test_a_manual_trade_with_the_old_code_enters_with_the_new_one(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)
    trade = {
        "trade_date": "2026-04-01",
        "ticker": "trpl4",
        "side": "buy",
        "quantity": "5",
        "unit_price": "30.00",
        "fees": "0",
        "currency": "BRL",
    }

    assert api.post("/trades", json=trade, headers=WEB).status_code == 201

    assert positions(api) == {"ISAE4": "155"}


def test_income_class_and_profile_follow_the_new_code(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    income = {"pay_date": "2025-06-10", "ticker": "TRPL4", "kind": "dividendo", "amount": "12.00"}
    assert api.post("/income", json=income, headers=WEB).status_code == 201
    api.put("/assets/TRPL4/profile", json={"sector": "Utilidade Pública"}, headers=WEB)

    rename(api)

    tickers = {e["ticker"] for e in api.get("/income", headers=WEB).json()["events"]}
    assert tickers == {"ISAE4"}
    profiles = {p["ticker"]: p for p in api.get("/assets/profiles", headers=WEB).json()}
    assert profiles["ISAE4"]["sector"] == "Utilidade Pública"


def test_removing_the_alias_brings_the_old_code_back(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)

    assert api.delete("/assets/aliases/TRPL4", headers=WEB).status_code == 204

    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}
    assert api.get("/assets/aliases", headers=WEB).json() == []


@pytest.mark.parametrize(
    "body",
    [
        {"old": "TRPL4", "new": "TRPL4"},
        {"old": "TRPL4", "new": "não é código"},
    ],
)
def test_invalid_aliases_are_refused(api: TestClient, body: dict[str, str]) -> None:
    sign_up(api)

    assert api.put("/assets/aliases", json=body, headers=WEB).status_code == 422


def test_a_loop_is_refused(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)

    response = api.put("/assets/aliases", json={"old": "ISAE4", "new": "TRPL4"}, headers=WEB)

    assert response.status_code == 422
    assert "ciclo" in response.json()["detail"]


def test_aliases_belong_to_their_owner(api: TestClient) -> None:
    """Isolamento: a troca de A não muda os lançamentos de B nem aparece para B (404)."""
    sign_up(api, "ana@example.com")
    send(api, FIRST)
    rename(api)
    sign_up(api, "bia@example.com")
    send(api, FIRST)

    assert api.get("/assets/aliases", headers=WEB).json() == []
    assert positions(api) == {"TRPL4": "100", "ISAE4": "50"}
    assert api.delete("/assets/aliases/TRPL4", headers=WEB).status_code == 404


def test_the_export_carries_the_aliases(api: TestClient) -> None:
    sign_up(api)
    send(api, FIRST)
    rename(api)

    body = api.get("/account/export", headers=WEB).json()

    assert body["version"] == 13
    assert body["ticker_aliases"] == [{"old": "TRPL4", "new": "ISAE4"}]
