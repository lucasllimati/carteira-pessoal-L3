"""A receber: lembrete, gasto dividido, avulso, todo mês, exportação e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_finance_reconciliation_routes import PASSWORD, WEB, link, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/receivables"
LOAN = {"who": "Bia", "note": "almoço", "amount": "50.00", "remind_on": "2026-12-05"}


def listed(api: TestClient) -> Any:
    found = api.get(URL, headers=WEB)
    assert found.status_code == 200, found.text
    return found.json()


def create(api: TestClient, **changes: object) -> str:
    created = api.post(URL, json={**LOAN, **changes}, headers=WEB)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def split(api: TestClient, account: str, own: str = "500.00") -> str:
    market = spend(api, account, "-1500.00", "Mercado", "Mercado")
    share = api.put(f"/finance/reconciliation/{market}/share", json={"own_share": own}, headers=WEB)
    assert share.status_code == 204
    return market


def test_a_split_expense_waits_until_the_money_comes_back(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account)
    [item] = listed(api)["open"]
    assert (item["id"], item["amount"], item["remind_on"]) == (None, "1000.00", None)

    create(api, expense_id=market, amount=None)
    [item] = listed(api)["open"]
    assert (item["who"], item["amount"], item["expense"]["id"]) == ("Bia", "1000.00", market)
    summary = api.get("/finance/summary?month=2026-11", headers=WEB).json()
    assert summary["receivable"] == "1000.00"

    link(api, market, spend(api, account, "400.00", "Pix Bia"))
    assert listed(api)["open"][0]["amount"] == "600.00"
    link(api, market, spend(api, account, "600.00", "Pix Caio"))
    assert listed(api) == {"open": [], "received": []}


def test_a_loose_loan_is_received_and_can_come_back(api: TestClient) -> None:
    sign_up(api)
    loan = create(api)
    received = f"{URL}/{loan}/received"
    assert api.put(received, headers=WEB).status_code == 204
    found = listed(api)
    assert found["open"] == []
    assert [r["who"] for r in found["received"]] == ["Bia"]
    assert api.put(received, headers=WEB).status_code == 409

    assert api.delete(received, headers=WEB).status_code == 204
    assert [r["id"] for r in listed(api)["open"]] == [loan]
    assert api.delete(f"{URL}/{loan}", headers=WEB).status_code == 204
    assert listed(api) == {"open": [], "received": []}


def test_every_month_moves_to_the_next_one(api: TestClient) -> None:
    sign_up(api)
    loan = create(api, monthly=True, remind_on="2026-01-31")
    assert api.put(f"{URL}/{loan}/received", headers=WEB).status_code == 204
    assert listed(api)["open"][0]["remind_on"] == "2026-02-28"


def test_what_is_refused(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account)
    whole = spend(api, account, "-30.00", "Feira", "Mercado")
    create(api, expense_id=market, amount=None)

    def status(**changes: object) -> int:
        return api.post(URL, json={**LOAN, **changes}, headers=WEB).status_code

    assert status(expense_id=market) == 409  # já tem lembrete
    assert status(expense_id=whole) == 409  # não falta receber nada
    assert status(amount=None) == 422
    assert status(who="   ") == 422
    reminder = listed(api)["open"][0]["id"]
    assert api.put(f"{URL}/{reminder}/received", headers=WEB).status_code == 409


def test_who_owes_is_sealed_and_exported(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    loan = create(api)
    change = {**LOAN, "who": "Caio", "amount": "70.00"}
    assert api.put(f"{URL}/{loan}", json=change, headers=WEB).status_code == 204
    with engine.connect() as connection:
        raw = connection.execute(text("SELECT who, note FROM finance_receivables")).one()
    assert b"Caio" not in bytes(raw.who)
    assert b"almo" not in bytes(raw.note)
    [exported] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "finance"
    ]["receivables"]
    assert (exported["who"], exported["amount"]) == ("Caio", "70.00")


def test_another_person_sees_and_changes_nothing(api: TestClient) -> None:
    market = split(api, sign_up(api))
    loan = create(api)
    sign_up(api, "bia@example.com")

    assert listed(api) == {"open": [], "received": []}
    assert api.put(f"{URL}/{loan}", json=LOAN, headers=WEB).status_code == 404
    assert api.put(f"{URL}/{loan}/received", headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{loan}/received", headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{loan}", headers=WEB).status_code == 404
    body = {**LOAN, "expense_id": market, "amount": None}
    assert api.post(URL, json=body, headers=WEB).status_code == 404


def test_a_session_and_the_app_are_required(api: TestClient) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)
    assert api.post(URL, json=LOAN).status_code == 403
