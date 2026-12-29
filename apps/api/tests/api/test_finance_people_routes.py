"""Extrato por pessoa, divisão de sempre, fatura conferida, estorno sugerido e isolamento."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, flow, sign_up, spend
from test_finance_settlement_routes import assign, loan, owing, settle

pytestmark = pytest.mark.integration

RULES = "/finance/split-rules"


def people(api: TestClient) -> dict[str, Any]:
    found = api.get("/finance/people", headers=WEB).json()["people"]
    return {p["who"]: p for p in found}


def sums(person: Any) -> tuple[str, str, str, str]:
    return person["spent"], person["paid"], person["owed"], person["credit"]


def new_card(api: TestClient) -> str:
    body = {
        "name": "Cartão",
        "institution": "nubank",
        "kind": "credit_card",
        "currency": "BRL",
        "opening_balance": "0",
        "opening_date": "2026-01-01",
        "closing_day": 10,
        "due_day": 17,
    }
    done = api.post("/finance/accounts", json=body, headers=WEB)
    assert done.status_code == 201, done.text
    return str(done.json()["id"])


def csv(api: TestClient, account: str, *lines: str) -> Any:
    content = "Data;Descrição;Valor\n" + "\n".join(lines) + "\n"
    done = api.post(
        "/finance/imports",
        data={
            "account_id": account,
            "mapping": '{"date": "Data", "description": "Descrição", "amount": "Valor"}',
        },
        files={"file": ("extrato.csv", content.encode(), "text/csv")},
        headers=WEB,
    )
    assert done.status_code in {200, 201}, done.text
    return done.json()


def test_the_statement_keeps_who_paid(api: TestClient) -> None:
    account = sign_up(api)
    first = spend(api, account, "-100.00", "Um", "Mercado")
    second = spend(api, account, "-80.00", "Dois", "Mercado")
    assert assign(api, first, second).status_code == 204
    loan(api, "50.00")
    assert sums(people(api)["Bia"]) == ("230.00", "0.00", "230.00", "0.00")

    keys = owing(api)
    income = spend(api, account, "110.00", "Pix recebido")
    items: list[dict[str, object]] = [
        {"receivable_id": keys["Um"]},
        {"receivable_id": keys["Dois"], "amount": "10.00"},
    ]
    assert settle(api, items, income_id=income).status_code == 200
    bia = people(api)["Bia"]
    assert sums(bia) == ("230.00", "110.00", "120.00", "0.00")
    assert sorted(li["amount"] for li in bia["lines"] if li["kind"] == "paid") == [
        "10.00",
        "100.00",
    ]


def test_loans_and_credit_are_in_the_statement(api: TestClient) -> None:
    account = sign_up(api)
    key = loan(api, "50.00", who="Caio")
    income = spend(api, account, "70.00", "Pix recebido")
    done = settle(api, [{"receivable_id": key}], income_id=income, keep_for="Caio")
    assert done.status_code == 200
    assert sums(people(api)["Caio"]) == ("50.00", "50.00", "0.00", "20.00")


def test_a_split_rule_divides_what_is_imported(api: TestClient) -> None:
    account = sign_up(api)
    old = spend(api, account, "-40.00", "FEIRA LIVRE", "Mercado")
    body = {"who": "Bia", "pattern": "feira", "account_id": None, "own_pct": "50"}
    rule = api.post(RULES, json=body, headers=WEB)
    assert rule.status_code == 201, rule.text
    assert api.post(RULES, json=body, headers=WEB).status_code in {400, 422}  # repetida

    csv(api, account, "10/11/2026;FEIRA LIVRE;-90,00", "11/11/2026;POSTO;-30,00")
    bia = people(api)["Bia"]
    assert sums(bia) == ("45.00", "0.00", "45.00", "0.00")

    path = f"{RULES}/{rule.json()['id']}/existing?since=2026-01-01"
    assert api.get(path, headers=WEB).json() == {"count": 1}
    assert api.post(path, headers=WEB).json() == {"count": 1}
    assert api.post(path, headers=WEB).json() == {"count": 0}  # nunca duas vezes
    assert sums(people(api)["Bia"]) == ("65.00", "0.00", "65.00", "0.00")
    assert old in {li["entry"]["id"] for li in people(api)["Bia"]["lines"]}

    gone = f"{RULES}/{rule.json()['id']}"
    assert api.delete(gone, headers=WEB).status_code == 204
    assert api.get(RULES, headers=WEB).json() == []
    assert sums(people(api)["Bia"])[0] == "65.00"  # o que dividiu, fica


def test_without_a_store_only_a_card(api: TestClient) -> None:
    account = sign_up(api)
    body = {"who": "Bia", "own_pct": "0", "account_id": account}
    assert api.post(RULES, json=body, headers=WEB).status_code in {400, 422}
    body["account_id"] = new_card(api)
    assert api.post(RULES, json=body, headers=WEB).status_code == 201


def test_the_invoice_is_compared_with_the_bank(api: TestClient) -> None:
    sign_up(api)
    card = new_card(api)
    spend(api, card, "-100.00", "LOJA A", day="2026-11-02")
    near = spend(api, card, "-30.00", "LOJA B", day="2026-11-11")  # já é da próxima
    path = f"/finance/cards/{card}/invoice"
    month = {"month": "2026-11"}

    def check(total: str | None) -> Any:
        done = api.put(f"{path}/check", params=month, json={"total": total}, headers=WEB)
        assert done.status_code == 204, done.text
        return api.get(path, params=month, headers=WEB).json()["check"]

    assert check("100.00") == {"bank_total": "100.00", "difference": "0.00", "hints": []}
    found = check("130.00")
    assert found["difference"] == "30.00"
    assert [(h["kind"], h["transaction_id"]) for h in found["hints"]] == [("neighbor", near)]
    assert [h["kind"] for h in check("0.00")["hints"]] == ["extra"]
    assert check(None) is None


def test_a_card_refund_suggests_its_purchase(api: TestClient) -> None:
    sign_up(api)
    card = new_card(api)
    bought = spend(api, card, "-200.00", "LOJA AZUL SP", "Mercado", day="2026-10-05")
    spend(api, card, "-60.00", "LOJA VERDE", "Mercado", day="2026-11-03")
    refund = spend(api, card, "60.00", "ESTORNO LOJA AZUL", day="2026-11-04")
    found = api.get("/finance/reconciliation?month=2026-11", headers=WEB).json()["suggestions"]
    [one] = [s for s in found if s["income_id"] == refund]
    assert (one["expense"]["id"], one["reason"]) == (bought, "refund")


def test_nobody_sees_or_changes_someone_elses(api: TestClient) -> None:
    account = sign_up(api)
    card = new_card(api)
    assign(api, spend(api, account, "-100.00", "Um", "Mercado"))
    body = {"who": "Bia", "account_id": card, "own_pct": "0"}
    rule = api.post(RULES, json=body, headers=WEB).json()["id"]
    before = flow(api)

    api.cookies.clear()
    sign_up(api, "outra@example.com")
    assert people(api) == {}
    assert api.get(RULES, headers=WEB).json() == []
    path = f"{RULES}/{rule}"
    assert api.post(RULES, json=body, headers=WEB).status_code == 404  # cartão de outra
    mine = {"who": "Bia", "pattern": "feira", "own_pct": "0"}
    assert api.put(path, json=mine, headers=WEB).status_code == 404
    assert api.delete(path, headers=WEB).status_code == 404
    assert api.get(f"{path}/existing?since=2026-01-01", headers=WEB).status_code == 404
    assert api.post(f"{path}/existing?since=2026-01-01", headers=WEB).status_code == 404
    check = f"/finance/cards/{card}/invoice/check?month=2026-11"
    assert api.put(check, json={"total": "1.00"}, headers=WEB).status_code == 404
    assert api.delete(f"{RULES}/{uuid.uuid4()}", headers=WEB).status_code == 404
    assert before is not None


def test_the_trip_limit_says_who_still_owes(api: TestClient) -> None:
    account = sign_up(api)
    trip = spend(api, account, "-100.00", "Hotel", "Mercado")
    other = spend(api, account, "-80.00", "Padaria", "Mercado")
    assert assign(api, trip, other).status_code == 204
    marks = {"tags": ["Viagem"], "reconciled": False}
    done = api.put(f"/finance/transactions/{trip}/marks", json=marks, headers=WEB)
    assert done.status_code == 204, done.text
    limit = {"tag": "viagem", "amount": "500.00"}
    assert api.put("/finance/tag-limits", json=limit, headers=WEB).status_code == 204
    [found] = api.get("/finance/tag-limits", headers=WEB).json()
    assert found["owed"] == [{"who": "Bia", "amount": "100.00"}]
