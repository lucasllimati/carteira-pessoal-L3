"""Conciliar: caixinhas, reembolsos ligados, origem da renda e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
MONTH = "2026-11"
URL = f"/finance/reconciliation?month={MONTH}"


def sign_up(api: TestClient, email: str = "ana@example.com") -> str:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201
    account = {
        "name": "Conta",
        "institution": "nubank",
        "kind": "checking",
        "currency": "BRL",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
    }
    created = api.post("/finance/accounts", json=account, headers=WEB)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def category(api: TestClient, name: str) -> str:
    found = api.get("/finance/categories", headers=WEB).json()
    return str(next(c["id"] for c in found if c["name"] == name))


def spend(
    api: TestClient,
    account: str,
    amount: str,
    text: str,
    name: str | None = None,
    *,
    day: str = "2026-11-10",
) -> str:
    body = {
        "account_id": account,
        "posted_on": day,
        "amount": amount,
        "description": text,
        "category_id": category(api, name) if name else None,
    }
    created = api.post("/finance/transactions", json=body, headers=WEB)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def flow(api: TestClient, month: str = MONTH) -> tuple[str, str]:
    trend = api.get(f"/finance/summary?month={month}", headers=WEB).json()["trend"]
    found = next(f for f in trend if f["month"] == month)
    return found["income"], found["expense"]


def link(api: TestClient, expense: str, income: str, amount: str | None = None) -> Any:
    body = {"expense_id": expense, "income_id": income, "amount": amount}
    return api.post("/finance/reimbursements", json=body, headers=WEB)


def test_the_box_is_neither_income_nor_spending(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "1000.00", "Salario empresa", "Salário")
    spend(api, account, "2000.00", "Lucros", "Lucros e dividendos da empresa")
    spend(api, account, "-1500.00", "Aplicação RDB", "Outros")  # até o escolhido à mão
    spend(api, account, "1500.00", "Resgate RDB")
    spend(api, account, "-1500.00", "Aluguel", "Moradia")
    assert flow(api) == ("4500.00", "3000.00")

    found = api.get(f"/finance/savings?month={MONTH}", headers=WEB).json()["found"]
    assert {(b["pattern"], b["stored"], b["taken"], b["count"]) for b in found} == {
        ("APLICACAO RDB", "1500.00", "0.00", 1),
        ("RESGATE RDB", "0.00", "1500.00", 1),
    }
    patterns = [b["pattern"] for b in found]
    done = api.post("/finance/savings", json={"patterns": patterns}, headers=WEB)

    assert done.json() == {"changed": 2}
    assert flow(api) == ("3000.00", "1500.00")
    after = api.get(f"/finance/savings?month={MONTH}", headers=WEB).json()
    assert after == {"found": [], "month": {"stored": "1500.00", "taken": "1500.00", "count": 2}}
    # O próximo já entra fora dos totais, e confirmar de novo não repete as regras.
    spend(api, account, "200.00", "Resgate RDB")
    assert flow(api) == ("3000.00", "1500.00")
    api.post("/finance/savings", json={"patterns": patterns}, headers=WEB)
    assert len(api.get("/finance/rules", headers=WEB).json()) == 2


def test_a_text_the_person_wrote_works_for_both_sides(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-300.00", "Meu pote")
    spend(api, account, "100.00", "Meu pote")

    done = api.post("/finance/savings", json={"patterns": ["meu pote"]}, headers=WEB)

    assert done.json() == {"changed": 2}
    assert flow(api) == ("0.00", "0.00")
    short = api.post("/finance/savings", json={"patterns": ["ab"]}, headers=WEB)
    assert short.status_code == 422


def test_a_reimbursed_purchase_counts_only_my_share(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "3000.00", "Salario", "Salário", day="2026-11-05")
    market = spend(api, account, "-1500.00", "Supermercado", "Mercado")
    pix = [spend(api, account, "500.00", f"Pix recebido {n}") for n in ("Bia", "Caio")]
    assert flow(api) == ("4000.00", "1500.00")
    before = api.get(URL, headers=WEB).json()
    assert set(before["pending"]) == set(pix)
    assert {(x["income_id"], x["expense"]["id"]) for x in before["suggestions"]} == {
        (income, market) for income in pix
    }

    links = [link(api, market, income) for income in pix]

    assert [r.status_code for r in links] == [201, 201]
    assert flow(api) == ("3000.00", "500.00")
    after = api.get(URL, headers=WEB).json()
    assert after["pending"] == []
    assert {(t["kind"], t["total"]) for t in after["totals"]} == {
        ("income", "3000.00"),
        ("expense", "500.00"),
    }
    assert [r["amount"] for r in after["reimbursements"]] == ["500.00", "500.00"]
    # O extrato continua inteiro, com o que voltou ao lado, e o saldo da conta não muda.
    listed = api.get(f"/finance/transactions?month={MONTH}", headers=WEB).json()
    assert next((t["amount"], t["reimbursed"]) for t in listed if t["id"] == market) == (
        "-1500.00",
        "1000.00",
    )
    assert api.get("/finance/accounts", headers=WEB).json()[0]["balance"] == "2500.00"
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert len(exported["finance"]["reimbursements"]) == 2

    undone = api.delete(f"/finance/reimbursements/{links[0].json()['id']}", headers=WEB)
    assert undone.status_code == 204
    assert flow(api) == ("3500.00", "1000.00")


def test_the_reimbursement_of_the_next_month_goes_back_to_the_purchase(api: TestClient) -> None:
    account = sign_up(api)
    dinner = spend(api, account, "-200.00", "Jantar", "Lazer", day="2026-10-30")
    pix = spend(api, account, "250.00", "Pix", day="2026-11-02")

    assert link(api, dinner, pix, "150.00").status_code == 201

    assert flow(api, "2026-10") == ("0.00", "50.00")
    assert flow(api) == ("100.00", "0.00")
    seen = api.get(URL, headers=WEB).json()
    assert seen["pending"] == [pix]
    assert seen["transactions"][0]["reimbursed"] == "150.00"
    days = api.get("/finance/days?month=2026-10", headers=WEB).json()
    assert [d["expense"] for d in days] == ["50.00"]


def test_what_cannot_be_linked(api: TestClient) -> None:
    account = sign_up(api)
    bought = spend(api, account, "-100.00", "Compra")
    pix = spend(api, account, "80.00", "Pix")

    assert link(api, pix, bought).status_code == 409
    assert link(api, bought, pix, "80.01").status_code == 422
    assert link(api, bought, pix).status_code == 201
    assert link(api, bought, pix).status_code == 409
    change = {
        "account_id": account,
        "posted_on": "2026-11-10",
        "amount": "10.00",
        "description": "Pix",
    }
    assert api.put(f"/finance/transactions/{pix}", json=change, headers=WEB).status_code == 409
    # Apagar um dos lados desfaz a ligação.
    assert api.delete(f"/finance/transactions/{pix}", headers=WEB).status_code == 204
    assert flow(api) == ("0.00", "100.00")


def test_money_that_came_back_leaves_the_totals(api: TestClient) -> None:
    account = sign_up(api)
    pix = spend(api, account, "700.00", "Pix da minha outra conta")
    out = spend(api, account, "-5.00", "Tarifa")

    own = f"/finance/reconciliation/{pix}/own-money"
    assert api.put(own, headers=WEB).status_code == 204
    assert flow(api) == ("0.00", "5.00")
    assert api.get(URL, headers=WEB).json()["pending"] == [out]
    # A saída para guardar também.
    assert api.put(own.replace(pix, out), headers=WEB).status_code == 204
    assert flow(api) == ("0.00", "0.00")


def test_every_account_and_card_is_listed_with_what_is_left_to_say(api: TestClient) -> None:
    account = sign_up(api)
    card = {
        "name": "Cartão",
        "institution": "nubank",
        "kind": "credit_card",
        "currency": "BRL",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
        "closing_day": 5,
        "due_day": 12,
    }
    created = api.post("/finance/accounts", json=card, headers=WEB)
    assert created.status_code == 201, created.text
    bought = spend(api, str(created.json()["id"]), "-90.00", "Compra no cartão")
    refund = spend(api, str(created.json()["id"]), "10.00", "Estorno")
    known = spend(api, account, "-20.00", "Padaria", "Mercado")
    spend(api, account, "-1.00", "Mês passado", day="2026-10-31")
    spend(api, account, "5.00", "Pix do mês seguinte", day="2026-12-03")

    seen = api.get(URL, headers=WEB).json()

    assert {t["id"] for t in seen["transactions"]} == {bought, refund, known}
    assert set(seen["pending"]) == {bought, refund}


def test_another_person_sees_and_links_nothing(api: TestClient) -> None:
    account = sign_up(api)
    bought = spend(api, account, "-100.00", "Compra caixinha")
    pix = spend(api, account, "80.00", "Pix")
    linked = link(api, bought, pix).json()["id"]

    mine = sign_up(api, "bia@example.com")
    own = spend(api, mine, "50.00", "Pix")

    assert link(api, bought, own).status_code == 404
    assert api.delete(f"/finance/reimbursements/{linked}", headers=WEB).status_code == 404
    assert api.put(f"/finance/reconciliation/{pix}/own-money", headers=WEB).status_code == 404
    seen = api.get(URL, headers=WEB).json()
    assert (seen["suggestions"], seen["reimbursements"]) == ([], [])
    assert [t["id"] for t in seen["transactions"]] == [own]
    assert api.get(f"/finance/savings?month={MONTH}", headers=WEB).json()["found"] == []


def test_a_session_and_the_app_are_required(api: TestClient) -> None:
    account = sign_up(api)
    pix = spend(api, account, "80.00", "Pix")
    assert api.put(f"/finance/reconciliation/{pix}/own-money").status_code == 403
    api.cookies.clear()
    assert api.get(URL, headers=WEB).status_code == 401
    assert api.get(f"/finance/savings?month={MONTH}", headers=WEB).status_code == 401


def share(api: TestClient, expense: str, own: str | None) -> int:
    url = f"/finance/reconciliation/{expense}/share"
    return api.put(url, json={"own_share": own}, headers=WEB).status_code


def test_a_split_expense_counts_my_share_before_the_money_comes_back(api: TestClient) -> None:
    account = sign_up(api)
    market = spend(api, account, "-1500.00", "Supermercado", "Mercado", day="2026-10-20")

    assert share(api, market, "500.00") == 204

    assert flow(api, "2026-10") == ("0.00", "500.00")
    # O que falta receber aparece também nos outros meses, e diminui a cada Pix ligado.
    seen = api.get(URL, headers=WEB).json()["receivable"]
    assert [(r["expense"]["own_share"], r["missing"]) for r in seen] == [("500.00", "1000.00")]
    first = spend(api, account, "400.00", "Pix")
    assert link(api, market, first).status_code == 201
    assert api.get(URL, headers=WEB).json()["receivable"][0]["missing"] == "600.00"
    assert flow(api, "2026-10") == ("0.00", "500.00")
    totals = api.get("/finance/reconciliation?month=2026-10", headers=WEB).json()["totals"]
    assert [(t["kind"], t["total"]) for t in totals] == [("expense", "500.00")]
    # Devolveram mais que o combinado: o gasto cai junto, e nada falta.
    second = spend(api, account, "700.00", "Pix")
    assert link(api, market, second).status_code == 201
    assert flow(api, "2026-10") == ("0.00", "400.00")
    assert api.get(URL, headers=WEB).json()["receivable"] == []

    assert share(api, market, None) == 204
    assert flow(api, "2026-10") == ("0.00", "400.00")


def test_what_cannot_be_split(api: TestClient) -> None:
    account = sign_up(api)
    bought = spend(api, account, "-100.00", "Compra")
    pix = spend(api, account, "80.00", "Pix")
    lent = spend(api, account, "-90.00", "Amigo", "Para terceiros (a receber)")

    assert share(api, bought, "100.00") == 422
    assert share(api, bought, "-1.00") == 422
    assert share(api, pix, "10.00") == 409
    assert share(api, lent, "10.00") == 409
    assert share(api, bought, "0.00") == 204
    assert flow(api) == ("80.00", "0.00")
    change = {
        "account_id": account,
        "posted_on": "2026-11-10",
        "amount": "-10.00",
        "description": "Compra",
    }
    assert api.put(f"/finance/transactions/{bought}", json=change, headers=WEB).status_code == 409

    sign_up(api, "bia@example.com")
    assert share(api, bought, "10.00") == 404


def matches(api: TestClient, item: str, search: str = "") -> list[tuple[str, str | None]]:
    response = api.get(
        f"/finance/reconciliation/{item}/matches", params={"search": search}, headers=WEB
    )
    assert response.status_code == 200
    return [(m["transaction"]["description"], m["reason"]) for m in response.json()["items"]]


def test_the_other_side_can_be_from_any_period(api: TestClient) -> None:
    account = sign_up(api)
    old = spend(api, account, "-79.90", "Internet", day="2026-01-05")
    spend(api, account, "-300.00", "Curso", day="2026-12-20")
    pix = spend(api, account, "80.00", "Pix do vizinho", day="2026-11-07")

    assert [name for name, _ in matches(api, pix)] == ["Curso", "Internet"]
    assert [name for name, _ in matches(api, pix, "79,9")] == ["Internet"]
    assert [name for name, _ in matches(api, pix, "íntern")] == ["Internet"]
    assert [name for name, _ in matches(api, old)] == ["Pix do vizinho"]
    assert link(api, old, pix).status_code == 201
    assert matches(api, pix) == [("Curso", None)]


def test_the_change_of_a_reimbursement_does_not_stay_pending(api: TestClient) -> None:
    account = sign_up(api)
    bill = spend(api, account, "-79.90", "Internet", "Moradia")
    pix = spend(api, account, "80.00", "Pix do vizinho")
    seen = api.get(URL, headers=WEB).json()
    assert [(s["income_id"], s["expense"]["id"], s["reason"]) for s in seen["suggestions"]] == [
        (pix, bill, "amount")
    ]

    assert link(api, bill, pix).status_code == 201

    seen = api.get(URL, headers=WEB).json()
    assert seen["pending"] == []
    assert seen["suggestions"] == []
    # Os 10 centavos entraram de verdade: contam, em "Reembolsos".
    assert flow(api) == ("0.10", "0.00")
    summary = api.get("/finance/summary?month=2026-11", headers=WEB).json()
    assert summary["to_reconcile"] == 0


def test_last_month_teaches_this_month(api: TestClient) -> None:
    account = sign_up(api)
    before = spend(api, account, "-79.90", "Telecom", day="2026-10-05")
    paid = spend(api, account, "80.00", "Pix do vizinho", day="2026-10-07")
    assert link(api, before, paid).status_code == 201
    now = spend(api, account, "-91.50", "Telecom", day="2026-11-05")
    pix = spend(api, account, "85.00", "Pix do vizinho", day="2026-11-07")

    seen = api.get(URL, headers=WEB).json()

    assert [(s["income_id"], s["expense"]["id"], s["reason"]) for s in seen["suggestions"]] == [
        (pix, now, "habit")
    ]
    assert matches(api, pix)[0] == ("Telecom", "habit")


def test_the_other_months_say_how_many_are_left(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-10.00", "Um", day="2026-09-05")
    spend(api, account, "-10.00", "Dois", day="2026-12-05")
    spend(api, account, "-10.00", "Três", day="2026-12-06")
    spend(api, account, "-10.00", "Quatro", "Mercado", day="2026-12-07")
    spend(api, account, "-10.00", "Cinco")

    seen = api.get(URL, headers=WEB).json()

    assert seen["other_months"] == [
        {"month": "2026-09", "count": 1},
        {"month": "2026-12", "count": 2},
    ]
    assert len(seen["pending"]) == 1
    assert api.get("/finance/summary?month=2026-12", headers=WEB).json()["to_reconcile"] == 2


def test_the_box_is_never_a_suggested_reimbursement(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-40.00", "Barbeiro")
    spend(api, account, "40.00", "Resgate RDB")

    assert api.get(URL, headers=WEB).json()["suggestions"] == []


def test_another_person_finds_no_match(api: TestClient) -> None:
    account = sign_up(api)
    pix = spend(api, account, "80.00", "Pix")
    sign_up(api, "bia@example.com")

    url = f"/finance/reconciliation/{pix}/matches"
    assert api.get(url, headers=WEB).status_code == 404
