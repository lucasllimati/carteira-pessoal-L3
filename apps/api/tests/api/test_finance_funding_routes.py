"""De onde saiu o dinheiro: ordem, exceção, totais iguais, exportação e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import PASSWORD, WEB, flow, sign_up, spend

pytestmark = pytest.mark.integration

SALARY, PROFITS = "Salário", "Lucros e dividendos da empresa"


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def told(api: TestClient, month: str = "2026-12") -> list[tuple[str, str, str]]:
    body: Any = api.get(f"/finance/funding?month={month}", headers=WEB).json()
    names = {t["id"]: t["description"] for t in body["transactions"]}
    return [
        (
            names.get(f["source_id"], f["source"]),
            names.get(f["target_id"], f["target"]),
            f["amount"],
        )
        for f in body["flows"]
    ]


def choose(api: TestClient, expense: str, income: str | None) -> int:
    url = f"/finance/entries/{expense}/paid-by"
    return api.put(url, json={"income_id": income}, headers=WEB).status_code


def test_order_exception_and_totals_do_not_change(api: TestClient) -> None:
    account = sign_up(api)
    profits = spend(api, account, "900.00", "Lucros", PROFITS, day="2026-12-01")
    spend(api, account, "1000.00", "Salario", SALARY, day="2026-12-20")
    rent = spend(api, account, "-800.00", "Aluguel", "Moradia", day="2026-12-02")
    spend(api, account, "-300.00", "Mercado", "Mercado", day="2026-12-03")
    before = flow(api)

    assert told(api) == [
        ("Salario", "Aluguel", "800.00"),
        ("Salario", "Mercado", "200.00"),
        ("Lucros", "Mercado", "100.00"),
        ("Lucros", "left", "800.00"),
    ]

    assert choose(api, rent, profits) == 204
    assert told(api) == [
        ("Lucros", "Aluguel", "800.00"),
        ("Salario", "Mercado", "300.00"),
        ("Salario", "left", "700.00"),
        ("Lucros", "left", "100.00"),
    ]
    entry = api.get(f"/finance/entries/{rent}/paid-by", headers=WEB).json()
    assert entry["chosen_id"] == profits
    assert {o["description"] for o in entry["options"]} == {"Lucros", "Salario"}
    assert flow(api) == before
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["finance"]["paid_by"] == [{"expense_id": rent, "income_id": profits}]

    # Apagar a entrada só desfaz a escolha.
    assert api.delete(f"/finance/transactions/{profits}", headers=WEB).status_code == 204
    assert api.get(f"/finance/entries/{rent}/paid-by", headers=WEB).json()["chosen_id"] is None


def test_the_person_changes_the_order(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "100.00", "Lucros", PROFITS, day="2026-12-10")
    spend(api, account, "100.00", "Salario", SALARY, day="2026-12-10")
    spend(api, account, "-100.00", "Mercado", "Mercado", day="2026-12-10")
    ids = categories(api)
    order = [ids[PROFITS], ids[SALARY]]
    url = "/finance/funding/order"
    assert api.put(url, json={"category_ids": order}, headers=WEB).status_code == 204
    assert told(api)[0] == ("Lucros", "Mercado", "100.00")
    listed = api.get("/finance/funding?month=2026-12", headers=WEB).json()["order"]
    assert listed[:2] == order

    twice = {"category_ids": [order[0], order[0]]}
    assert api.put(url, json=twice, headers=WEB).status_code == 422
    wrong = {"category_ids": [ids["Mercado"]]}
    assert api.put(url, json=wrong, headers=WEB).status_code == 409
    assert api.put(url, json={"category_ids": []}, headers=WEB).status_code == 204
    assert told(api)[0] == ("Salario", "Mercado", "100.00")


def test_last_month_income_and_what_cannot_be_chosen(api: TestClient) -> None:
    account = sign_up(api)
    november = spend(api, account, "500.00", "Salario nov", SALARY, day="2026-11-30")
    october = spend(api, account, "500.00", "Salario out", SALARY, day="2026-10-30")
    rent = spend(api, account, "-200.00", "Aluguel", "Moradia", day="2026-12-02")
    market = spend(api, account, "-50.00", "Mercado", "Mercado", day="2026-12-02")
    assert choose(api, rent, november) == 204
    assert told(api) == [("Salario nov", "Aluguel", "200.00"), ("before", "Mercado", "50.00")]
    assert told(api, "2026-11") == [
        ("Salario nov", "Aluguel", "200.00"),
        ("Salario nov", "left", "300.00"),
    ]
    assert choose(api, rent, october) == 409
    assert choose(api, rent, market) == 409
    assert choose(api, november, november) == 409


def test_other_person_is_404(api: TestClient) -> None:
    account = sign_up(api)
    income = spend(api, account, "100.00", "Salario", SALARY, day="2026-12-10")
    expense = spend(api, account, "-10.00", "Mercado", "Mercado", day="2026-12-10")
    category = categories(api)[SALARY]
    api.cookies.clear()
    other = sign_up(api, "outra@example.com")
    mine = spend(api, other, "-10.00", "Feira", "Mercado", day="2026-12-10")
    assert choose(api, expense, None) == 404
    assert choose(api, mine, income) == 404
    assert api.get(f"/finance/entries/{expense}/paid-by", headers=WEB).status_code == 404
    order = {"category_ids": [category]}
    assert api.put("/finance/funding/order", json=order, headers=WEB).status_code == 404
    assert told(api) == [("before", "Feira", "10.00")]
