"""Lixeira de 30 dias: pôr de volta, conferências, exclusões do arquivo e isolamento."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from carteira.application.maintenance import purge_expired

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY = {
    "trade_date": "2026-01-10",
    "ticker": "ITSA4",
    "side": "buy",
    "quantity": "100",
    "unit_price": "10.00",
    "fees": "4.90",
}
CSV = b"data;ticker;operacao;quantidade;preco;custos\n10/01/2026;ITSA4;compra;100;10,00;4,90\n"


def login_as(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def post(api: TestClient, path: str, body: dict[str, Any]) -> str:
    response = api.post(path, json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def delete(api: TestClient, path: str) -> None:
    response = api.delete(path, headers=WEB)
    assert response.status_code == 204, response.text


def trash(api: TestClient) -> list[dict[str, Any]]:
    response = api.get("/trash", headers=WEB)
    assert response.status_code == 200, response.text
    found: list[dict[str, Any]] = response.json()
    return found


def restore(api: TestClient, item_id: str) -> Any:
    return api.post(f"/trash/{item_id}/restore", headers=WEB)


def account(api: TestClient) -> str:
    body = {
        "name": "Conta",
        "institution": "nubank",
        "kind": "checking",
        "opening_balance": "100.00",
        "opening_date": "2026-11-01",
    }
    return post(api, "/finance/accounts", body)


def spend(api: TestClient, account_id: str) -> str:
    body = {
        "account_id": account_id,
        "posted_on": "2026-11-10",
        "amount": "-30.00",
        "description": "Padaria da Ana",
    }
    return post(api, "/finance/transactions", body)


def test_deleted_trade_comes_back_as_it_was(api: TestClient) -> None:
    login_as(api)
    trade = post(api, "/trades", BUY)
    before = api.get("/trades").json()
    delete(api, f"/trades/{trade}")

    [item] = trash(api)
    assert (item["kind"], item["name"], item["side"], item["amount"]) == (
        "trade",
        "ITSA4",
        "buy",
        "1000.00",
    )
    assert restore(api, item["id"]).status_code == 204
    assert api.get("/trades").json() == before
    assert trash(api) == []
    assert api.get("/portfolio").json()["positions"][0]["total_cost"] == "1004.90"


def test_trade_that_no_longer_fits_stays_in_the_trash(api: TestClient) -> None:
    """A venda só cabe com a compra: sem ela, pôr de volta deixaria a posição negativa."""
    login_as(api)
    buy = post(api, "/trades", BUY)
    sale = post(api, "/trades", {**BUY, "side": "sell", "trade_date": "2026-02-10"})
    delete(api, f"/trades/{sale}")
    delete(api, f"/trades/{buy}")
    item = next(i for i in trash(api) if i["side"] == "sell")

    refused = restore(api, item["id"])

    assert refused.status_code == 409
    assert "posição" in refused.json()["detail"]
    assert api.get("/trades").json() == []
    assert len(trash(api)) == 2


def test_imported_trade_comes_back_and_the_file_does_not_repeat_it(api: TestClient) -> None:
    login_as(api)
    files = {"file": ("c.csv", CSV, "text/csv")}
    api.post("/imports", files=files, headers=WEB)
    [row] = api.get("/trades").json()
    delete(api, f"/trades/{row['id']}")

    assert restore(api, trash(api)[0]["id"]).status_code == 204
    assert api.get("/trades").json() == [row]
    api.post("/imports", files=files, headers=WEB)
    assert len(api.get("/trades").json()) == 1

    # A exclusão foi esquecida: sem a linha, o arquivo a traz de novo.
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert export["import_exclusions"] == []


def test_same_trade_typed_again_is_not_duplicated(api: TestClient) -> None:
    login_as(api)
    trade = post(api, "/trades", BUY)
    delete(api, f"/trades/{trade}")
    post(api, "/trades", BUY)

    refused = restore(api, trash(api)[0]["id"])

    assert refused.status_code == 409
    assert len(api.get("/trades").json()) == 1


def test_holding_comes_back_with_its_entries(api: TestClient) -> None:
    login_as(api)
    first = {"entry_date": "2026-05-01", "kind": "deposit", "amount": "1000.00"}
    body = {"name": "CDB", "asset_class": "renda_fixa", "first_entry": first}
    holding = post(api, "/holdings", body)
    entry = {"entry_date": "2026-10-31", "kind": "balance", "amount": "1085.40"}
    post(api, f"/holdings/{holding}/entries", entry)
    before = api.get(f"/holdings/{holding}").json()
    delete(api, f"/holdings/{holding}")

    [item] = trash(api)
    assert (item["kind"], item["name"], item["amount"]) == ("holding", "CDB", None)
    assert restore(api, item["id"]).status_code == 204
    assert api.get(f"/holdings/{holding}").json() == before


def test_income_comes_back(api: TestClient) -> None:
    login_as(api)
    post(api, "/trades", BUY)
    body = {"ticker": "ITSA4", "kind": "dividendo", "pay_date": "2026-06-10", "amount": "12.50"}
    income = post(api, "/income", body)
    before = api.get("/income").json()
    delete(api, f"/income/{income}")

    [item] = trash(api)
    assert (item["kind"], item["side"], item["amount"]) == ("income", "dividendo", "12.50")
    assert restore(api, item["id"]).status_code == 204
    assert api.get("/income").json() == before


def test_finance_transaction_comes_back_sealed_in_the_bank(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    login_as(api)
    row = spend(api, account(api))
    before = api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB).json()
    delete(api, f"/finance/transactions/{row}")

    [item] = trash(api)
    assert (item["name"], item["amount"], item["on_date"]) == (
        "Padaria da Ana",
        "-30.00",
        "2026-11-10",
    )
    with session_factory() as session:
        stored = session.execute(text("SELECT rows::text FROM deleted_items")).scalar_one()
    assert "Padaria" not in stored
    assert restore(api, item["id"]).status_code == 204
    after = api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB).json()
    assert after == before


def test_finance_transaction_without_its_account_is_refused(api: TestClient) -> None:
    login_as(api)
    owner = account(api)
    delete(api, f"/finance/transactions/{spend(api, owner)}")
    delete(api, f"/finance/accounts/{owner}")

    refused = restore(api, trash(api)[0]["id"])

    assert refused.status_code == 409
    assert "conta" in refused.json()["detail"]


def test_trash_is_isolated_and_can_be_emptied(api: TestClient) -> None:
    login_as(api)
    for day in ("2026-01-10", "2026-01-11", "2026-01-12"):
        delete(api, f"/trades/{post(api, '/trades', {**BUY, 'trade_date': day})}")
    item = trash(api)[0]["id"]
    ana = dict(api.cookies)

    login_as(api, "bia@example.com")
    assert trash(api) == []
    assert restore(api, item).status_code == 404
    assert api.delete(f"/trash/{item}", headers=WEB).status_code == 404
    delete(api, "/trash")

    api.cookies.clear()
    api.cookies.update(ana)
    delete(api, f"/trash/{item}")
    assert len(trash(api)) == 2
    delete(api, "/trash")
    assert trash(api) == []


def test_trash_ends_after_thirty_days(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    login_as(api)
    delete(api, f"/trades/{post(api, '/trades', BUY)}")
    [item] = trash(api)
    with session_factory() as session:
        session.execute(text("UPDATE deleted_items SET created_at = now() - interval '31 days'"))
        session.commit()

    assert trash(api) == []
    assert restore(api, item["id"]).status_code == 404
    with session_factory() as session:
        gone = purge_expired(session, datetime.now(UTC), audit_keep=timedelta(days=730))
        session.commit()
    assert gone.trash == 1


def test_export_lists_the_trash(api: TestClient) -> None:
    login_as(api)
    delete(api, f"/trades/{post(api, '/trades', BUY)}")

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert [(i["kind"], i["name"]) for i in exported["trash"]] == [("trade", "ITSA4")]
