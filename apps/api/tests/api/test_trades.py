"""Extrato e lançamentos manuais: revalidação do ledger, origem, auditoria e isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY = {
    "trade_date": "2026-01-10",
    "ticker": "itsa4",
    "side": "buy",
    "quantity": "100",
    "unit_price": "10.00",
    "fees": "4.90",
}
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos",
        "10/01/2026;ITSA4;compra;100;10,00;4,90",
        "11/01/2026;ITSA4;compra;50;11,00;0",
    ]
).encode()


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def create(api: TestClient, **changes: str) -> str:
    response = api.post("/trades", json={**BUY, **changes}, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def position(api: TestClient, ticker: str = "ITSA4") -> dict[str, str] | None:
    positions = api.get("/portfolio").json()["positions"]
    return next((p for p in positions if p["ticker"] == ticker), None)


def test_manual_trade_enters_the_ledger_and_the_statement(api: TestClient) -> None:
    login_as(api, "ana@example.com")

    trade_id = create(api)

    [item] = api.get("/trades").json()
    assert item["id"] == trade_id
    assert (item["ticker"], item["side"], item["quantity"], item["unit_price"]) == (
        "ITSA4",
        "buy",
        "100",
        "10",
    )
    assert (item["total"], item["source"], item["import_file_name"]) == ("1004.90", "manual", None)
    assert position(api) is not None
    assert position(api)["total_cost"] == "1004.90"  # type: ignore[index]


def test_sale_larger_than_the_position_is_rejected_and_nothing_is_saved(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    create(api)

    response = api.post(
        "/trades",
        json={**BUY, "trade_date": "2026-02-01", "side": "sell", "quantity": "150"},
        headers=WEB,
    )

    assert response.status_code == 422
    assert len(api.get("/trades").json()) == 1


def test_update_replaces_the_manual_trade(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = create(api)

    response = api.put(f"/trades/{trade_id}", json={**BUY, "quantity": "200"}, headers=WEB)

    assert response.status_code == 200
    [item] = api.get("/trades").json()
    assert item["quantity"] == "200"
    assert position(api)["quantity"] == "200"  # type: ignore[index]


def test_deleting_a_buy_that_a_later_sale_needs_is_refused(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    buy_id = create(api)
    create(api, trade_date="2026-02-01", side="sell", quantity="50", fees="0")

    response = api.delete(f"/trades/{buy_id}", headers=WEB)

    assert response.status_code == 409
    assert len(api.get("/trades").json()) == 2


def test_manual_trade_can_be_deleted(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = create(api)

    assert api.delete(f"/trades/{trade_id}", headers=WEB).status_code == 204

    assert api.get("/trades").json() == []
    assert position(api) is None


def test_imported_trades_are_read_only_here(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    trade = api.get("/trades").json()[0]

    assert trade["source"] == "import"
    assert trade["import_file_name"] == "c.csv"
    assert api.delete(f"/trades/{trade['id']}", headers=WEB).status_code == 409
    assert api.put(f"/trades/{trade['id']}", json=BUY, headers=WEB).status_code == 409


def test_importing_the_same_business_later_does_not_duplicate_it(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    create(api)  # igual à primeira linha do CSV

    result = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB).json()

    assert (result["inserted"], result["duplicates"]) == (1, 1)
    assert len(api.get("/trades").json()) == 2


def test_identical_manual_trades_are_both_kept(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    create(api)
    create(api)

    assert len(api.get("/trades").json()) == 2
    assert position(api)["quantity"] == "200"  # type: ignore[index]


def test_changes_are_recorded_in_the_activity(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = create(api)
    api.delete(f"/trades/{trade_id}", headers=WEB)

    actions = [item["action"] for item in api.get("/account/activity", headers=WEB).json()]

    assert actions[:2] == ["trade.deleted", "trade.created"]


def test_users_never_touch_each_others_trades(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trade_id = create(api)
    login_as(api, "bia@example.com")

    assert api.get("/trades").json() == []
    assert api.put(f"/trades/{trade_id}", json=BUY, headers=WEB).status_code == 404
    assert api.delete(f"/trades/{trade_id}", headers=WEB).status_code == 404
    assert api.delete("/trades/nao-e-um-id", headers=WEB).status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {**BUY, "quantity": "0"},
        {**BUY, "unit_price": "-1"},
        {**BUY, "side": "aluguel"},
        {**BUY, "currency": "EUR"},
        {**BUY, "ticker": ""},
        {**BUY, "fees": "0.001"},
    ],
)
def test_invalid_trades_are_rejected(api: TestClient, payload: dict[str, str]) -> None:
    login_as(api, "ana@example.com")

    assert api.post("/trades", json=payload, headers=WEB).status_code == 422


def test_trade_routes_require_login_and_the_web_header(api: TestClient) -> None:
    assert api.get("/trades").status_code == 401
    assert api.post("/trades", json=BUY, headers=WEB).status_code == 401
    login_as(api, "ana@example.com")

    assert api.post("/trades", json=BUY).status_code == 403
    trade_id = create(api)
    assert api.put(f"/trades/{trade_id}", json=BUY).status_code == 403
    assert api.delete(f"/trades/{trade_id}").status_code == 403


def test_import_with_too_many_decimals_is_rejected_before_the_database(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    content = (
        b"data;ticker;operacao;quantidade;preco;custos\n10/01/2026;ITSA4;compra;0,00000000001;10;0"
    )

    response = api.post("/imports", files={"file": ("c.csv", content, "text/csv")}, headers=WEB)

    assert response.status_code == 422
    assert "casas decimais" in response.json()["detail"].lower()


def test_account_limit_blocks_new_trades(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.application import trades as trades_module  # noqa: PLC0415

    monkeypatch.setattr(trades_module, "MAX_TRADES_PER_USER", 1)
    login_as(api, "ana@example.com")
    create(api)

    response = api.post("/trades", json={**BUY, "trade_date": "2026-01-11"}, headers=WEB)

    assert response.status_code == 422
    assert "limite" in response.json()["detail"].lower()


def test_database_conflict_is_a_generic_409(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy.exc import IntegrityError  # noqa: PLC0415

    from carteira.application import trades as trades_module  # noqa: PLC0415

    def conflict(*_args: object, **_kwargs: object) -> None:
        raise IntegrityError("INSERT", {}, Exception("Failing row contains (segredo)"))

    monkeypatch.setattr(trades_module, "create_trade", conflict)
    login_as(api, "ana@example.com")

    response = api.post("/trades", json=BUY, headers=WEB)

    assert response.status_code == 409
    assert "segredo" not in response.text


@pytest.mark.parametrize("day", ["0026-01-10", "1969-12-31"])
def test_implausible_dates_are_rejected(api: TestClient, day: str) -> None:
    login_as(api, "ana@example.com")

    assert api.post("/trades", json={**BUY, "trade_date": day}, headers=WEB).status_code == 422


def test_ticker_with_invisible_characters_is_rejected(api: TestClient) -> None:
    login_as(api, "ana@example.com")

    response = api.post("/trades", json={**BUY, "ticker": "PETR4" + chr(0x200B)}, headers=WEB)

    assert response.status_code == 422
