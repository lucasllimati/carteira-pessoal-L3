"""A pagar: o que a pessoa deve a alguém, o pagamento que quita e a janela do lançamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_finance_entries_routes import read, save, totals
from test_finance_reconciliation_routes import PASSWORD, WEB, category, flow, sign_up, spend

pytestmark = pytest.mark.integration

DEBT = {
    "who": "Bia",
    "note": "Batata",
    "amount": "11.99",
    "bought_on": "2026-12-20",
    "remind_on": "2027-01-05",
}


def add(api: TestClient, **more: object) -> str:
    made = api.post("/finance/payables", headers=WEB, json={**DEBT, **more})
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def listed(api: TestClient) -> Any:
    return api.get("/finance/payables", headers=WEB).json()


def pay(api: TestClient, debt: str, payment: str | None) -> Any:
    return api.put(f"/finance/payables/{debt}/paid", headers=WEB, json={"payment_id": payment})


def test_the_payment_is_the_expense_and_keeps_the_purchase_day(
    api: TestClient, engine: Engine
) -> None:
    account = sign_up(api)
    debt = add(api)
    assert flow(api, "2026-12") == ("0.00", "0.00")  # anotar não é gasto
    with engine.connect() as connection:
        raw = connection.execute(text("SELECT who, note FROM finance_payables")).one()
    assert b"Bia" not in raw.who
    assert b"Batata" not in raw.note

    pix = spend(api, account, "-11.99", "Pix enviado", "Mercado", day="2027-01-02")
    query = "amount=11.99&near=2026-12-20&search="
    assert [e["id"] for e in api.get(f"/finance/payables/entries?{query}", headers=WEB).json()] == [
        pix
    ]
    assert pay(api, debt, pix).status_code == 204

    found = listed(api)
    assert found["open"] == []
    assert (found["paid"][0]["payment"]["id"], found["paid"][0]["paid_on"]) == (pix, "2027-01-02")
    assert flow(api, "2027-01") == ("0.00", "11.99")  # uma vez só, no mês do pagamento
    entry = read(api, pix)
    assert entry["transaction"]["reference_on"] == "2026-12-20"
    assert [d["note"] for d in entry["debts"]] == ["Batata"]
    # Já usado inteiro: não aparece para pagar outra.
    assert api.get(f"/finance/payables/entries?{query}", headers=WEB).json() == []
    assert pay(api, debt, pix).status_code == 409
    assert api.delete(f"/finance/payables/{debt}/paid", headers=WEB).status_code == 204
    assert [d["id"] for d in listed(api)["open"]] == [debt]


def test_a_smaller_payment_leaves_the_rest_to_pay(api: TestClient) -> None:
    account = sign_up(api)
    debt = add(api, amount="100.00")
    pix = spend(api, account, "-30.00", "Pix enviado", day="2027-01-02")
    assert pay(api, debt, pix).status_code == 204
    found = listed(api)
    assert [(d["who"], d["amount"], d["remind_on"]) for d in found["open"]] == [
        ("Bia", "70.00", "2027-01-05")
    ]
    assert [d["amount"] for d in found["paid"]] == ["30.00"]


def test_the_entry_window_pays_new_and_old_debts(api: TestClient) -> None:
    account = sign_up(api)
    debt = add(api)
    pix = spend(api, account, "-50.00", "Pix enviado", "Mercado", day="2027-01-02")
    market = category(api, "Mercado")
    new = {"who": "Bia", "note": "Suco", "bought_on": "2026-12-28", "amount": "38.01"}
    old = {"id": debt, "amount": "11.99"}

    too_much = save(api, pix, category_id=market, debts=[old, {**new, "amount": "38.02"}])
    assert too_much.status_code == 409
    assert [d["id"] for d in listed(api)["open"]] == [debt]  # tudo ou nada

    done = save(api, pix, category_id=market, debts=[old, new])
    assert done.status_code == 204, done.text
    assert sorted(d["amount"] for d in read(api, pix)["debts"]) == ["11.99", "38.01"]
    assert totals(api, "2027-01") == {"Mercado": "50.00"}
    # Sem dizer nada, fica como está; tirar da lista devolve ao que falta pagar.
    assert save(api, pix, category_id=market).status_code == 204
    assert len(read(api, pix)["debts"]) == 2
    assert save(api, pix, category_id=market, debts=[old]).status_code == 204
    assert [d["note"] for d in listed(api)["open"]] == ["Suco"]


def test_paid_in_cash_edit_and_delete(api: TestClient) -> None:
    sign_up(api)
    debt = add(api)
    url = f"/finance/payables/{debt}"
    assert api.put(url, headers=WEB, json={**DEBT, "amount": "12.00"}).status_code == 204
    assert pay(api, debt, None).status_code == 204
    assert listed(api)["paid"][0]["payment"] is None
    assert api.put(url, headers=WEB, json=DEBT).status_code == 409
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "finance"
    ]["payables"]
    assert [(p["who"], p["amount"]) for p in exported] == [("Bia", "12.00")]
    assert api.delete(url, headers=WEB).status_code == 204
    assert listed(api) == {"open": [], "paid": []}


def test_only_an_expense_of_the_same_person_pays(api: TestClient) -> None:
    account = sign_up(api)
    debt = add(api)
    income = spend(api, account, "11.99", "Pix recebido", day="2027-01-02")
    pix = spend(api, account, "-11.99", "Pix enviado", day="2027-01-02")
    assert pay(api, debt, income).status_code == 409
    sign_up(api, "outra@example.com")
    assert pay(api, debt, None).status_code == 404
    assert api.delete(f"/finance/payables/{debt}", headers=WEB).status_code == 404
    mine = add(api)
    assert pay(api, mine, pix).status_code == 404
    assert api.post("/finance/payables", headers=WEB, json={**DEBT, "who": " "}).status_code == 422


def test_how_to_pay_is_kept_and_may_change_when_paying(api: TestClient) -> None:
    sign_up(api)
    debt = add(api, method="pix")
    assert listed(api)["open"][0]["method"] == "pix"
    body = {"payment_id": None, "method": "cash"}
    assert api.put(f"/finance/payables/{debt}/paid", headers=WEB, json=body).status_code == 204
    assert listed(api)["paid"][0]["method"] == "cash"
    wrong = api.post("/finance/payables", headers=WEB, json={**DEBT, "method": "cheque"})
    assert wrong.status_code == 422
