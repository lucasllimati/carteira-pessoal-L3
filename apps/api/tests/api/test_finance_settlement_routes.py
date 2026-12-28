"""Acerto com a pessoa: um Pix paga vários, parcela ou compra toda, sobra e isolamento."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_finance_reconciliation_routes import PASSWORD, WEB, flow, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/receivables"
COLUMNS = {"date": "Data", "description": "Descrição", "amount": "Valor"}


def listed(api: TestClient) -> Any:
    return api.get(URL, headers=WEB).json()


def assign(api: TestClient, *expenses: str, who: str = "Bia") -> Any:
    body = {"who": who, "expense_ids": expenses, "remind_on": "2026-12-05"}
    return api.post(f"{URL}/assign", json=body, headers=WEB)


def settle(api: TestClient, items: list[dict[str, object]], **changes: object) -> Any:
    return api.post(f"{URL}/settle", json={"items": items, **changes}, headers=WEB)


def owing(api: TestClient) -> dict[str, str]:
    """O texto do gasto → o lembrete dele."""
    return {i["expense"]["description"]: i["id"] for i in listed(api)["open"] if i["expense"]}


def loan(api: TestClient, amount: str = "50.00", **changes: object) -> str:
    body = {"who": "Bia", "amount": amount, "remind_on": "2026-12-05", **changes}
    return str(api.post(URL, json=body, headers=WEB).json()["id"])


def test_one_transfer_pays_many_from_any_month(api: TestClient) -> None:
    account = sign_up(api)
    pix = spend(api, account, "-200.00", "Pix feito", day="2026-10-02")
    market = spend(api, account, "-180.00", "Mercado", "Mercado")
    mine = spend(api, account, "-70.00", "Feira", "Mercado")
    assert assign(api, pix, market).status_code == 204
    assert flow(api) == ("0.00", "70.00")

    income = spend(api, account, "400.00", "Pix recebido")
    owed = owing(api)
    done = settle(api, [{"receivable_id": key} for key in owed.values()], income_id=income)

    assert done.json() == {"paid": "380.00", "advanced": "0.00", "left": "20.00", "kept": False}
    assert listed(api)["open"] == []
    assert flow(api) == ("20.00", "70.00")  # a sobra é renda, como veio
    assert assign(api, mine, income).status_code == 409  # um não serve: nenhum muda
    assert listed(api)["open"] == []


def test_paying_less_keeps_the_rest_open(api: TestClient) -> None:
    account = sign_up(api)
    first = spend(api, account, "-100.00", "Um", "Mercado")
    second = spend(api, account, "-100.00", "Dois", "Mercado")
    assign(api, first, second)
    owed = owing(api)
    income = spend(api, account, "150.00", "Pix recebido")
    items: list[dict[str, object]] = [
        {"receivable_id": owed["Um"]},
        {"receivable_id": owed["Dois"]},
    ]
    assert settle(api, items, income_id=income).json()["paid"] == "150.00"
    [rest] = listed(api)["open"]
    assert (rest["expense"]["description"], rest["amount"]) == ("Dois", "50.00")
    assert settle(api, items[1:], income_id=income).status_code == 409  # não sobrou nada


def test_what_is_left_is_credit_and_pays_the_next_one(api: TestClient) -> None:
    account = sign_up(api)
    assign(api, spend(api, account, "-100.00", "Um", "Mercado"))
    income = spend(api, account, "130.00", "Pix recebido")
    done = settle(
        api, [{"receivable_id": owing(api)["Um"]}], income_id=income, keep_for="Bia"
    ).json()
    assert (done["left"], done["kept"]) == ("30.00", True)
    assert flow(api) == ("0.00", "0.00")
    [credit] = listed(api)["credits"]
    assert (credit["who"], credit["amount"]) == ("Bia", "30.00")

    assign(api, spend(api, account, "-20.00", "Dois", "Mercado"))
    paid = settle(api, [{"receivable_id": owing(api)["Dois"]}], credit_id=credit["id"])
    assert paid.json()["paid"] == "20.00"
    [credit] = listed(api)["credits"]
    assert credit["amount"] == "10.00"

    path = f"{URL}/credits/{credit['id']}"
    assert api.delete(path, headers=WEB).status_code == 204
    assert api.delete(path, headers=WEB).status_code == 404
    assert flow(api) == ("10.00", "0.00")


def test_the_whole_purchase_waits_for_the_next_installments(api: TestClient) -> None:
    account = sign_up(api)
    shoes = spend(api, account, "-90.00", "TENIS PARCELA 1/3", "Mercado", day="2026-10-10")
    assign(api, shoes)
    item = {"receivable_id": owing(api)["TENIS PARCELA 1/3"], "whole": True}
    income = spend(api, account, "270.00", "Pix recebido")
    done = settle(api, [item], income_id=income).json()
    assert (done["paid"], done["advanced"], done["left"]) == ("90.00", "180.00", "0.00")
    assert flow(api) == ("0.00", "0.00")

    lines = "Data;Descrição;Valor\n10/11/2026;TENIS PARCELA 2/3;-90,00\n"
    lines += "10/12/2026;TENIS PARCELA 3/3;-90,00\n11/12/2026;TENIS PARCELA 3/3;-95,00\n"
    sent = api.post(
        "/finance/imports",
        data={"account_id": account, "mapping": json.dumps(COLUMNS)},
        files={"file": ("extrato.csv", lines.encode(), "text/csv")},
        headers=WEB,
    )
    assert sent.status_code in {200, 201}, sent.text
    assert flow(api) == ("0.00", "0.00")
    assert flow(api, "2026-12") == ("0.00", "95.00")  # a outra compra igual é da pessoa
    assert listed(api)["credits"] == []
    assert listed(api)["open"] == []


def test_only_this_installment_leaves_the_others_alone(api: TestClient) -> None:
    account = sign_up(api)
    assign(api, spend(api, account, "-90.00", "TENIS PARCELA 1/3", "Mercado"))
    item: dict[str, object] = {"receivable_id": owing(api)["TENIS PARCELA 1/3"]}
    income = spend(api, account, "90.00", "Pix recebido")
    assert settle(api, [item], income_id=income).json()["advanced"] == "0.00"
    assert listed(api)["credits"] == []


def test_a_loan_enters_the_same_transfer_and_can_come_back(api: TestClient) -> None:
    account = sign_up(api)
    lent = loan(api)
    assign(api, spend(api, account, "-100.00", "Um", "Mercado"))
    income = spend(api, account, "150.00", "Pix recebido")
    items: list[dict[str, object]] = [
        {"receivable_id": lent},
        {"receivable_id": owing(api)["Um"]},
    ]
    assert settle(api, items, income_id=income).json()["left"] == "0.00"
    assert flow(api) == ("0.00", "0.00")
    assert listed(api)["credits"] == []  # pagou o empréstimo: não é crédito a usar

    assert api.delete(f"{URL}/{lent}/received", headers=WEB).status_code == 204
    assert flow(api) == ("50.00", "0.00")
    every_month = loan(api, "10.00", monthly=True)
    assert settle(api, [{"receivable_id": every_month}], income_id=income).status_code == 409


def test_who_is_sealed_exported_and_isolated(api: TestClient, engine: Engine) -> None:
    account = sign_up(api)
    expense = spend(api, account, "-100.00", "Um", "Mercado")
    assign(api, expense)
    income = spend(api, account, "130.00", "Pix recebido")
    owed = owing(api)["Um"]
    settle(api, [{"receivable_id": owed}], income_id=income, keep_for="Caio")
    with engine.connect() as connection:
        raw = connection.execute(text("SELECT who FROM finance_income_credits")).scalar_one()
    assert b"Caio" not in bytes(raw)
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    [saved] = exported["finance"]["income_credits"]
    assert (saved["who"], saved["amount"], saved["income_id"]) == ("Caio", "30.00", income)
    [credit] = listed(api)["credits"]

    other = sign_up(api, "bia@example.com")
    mine = spend(api, other, "130.00", "Pix")
    assert listed(api)["credits"] == []
    assert assign(api, expense).status_code == 404
    assert settle(api, [{"receivable_id": owed}], income_id=income).status_code == 404
    assert settle(api, [{"receivable_id": owed}], income_id=mine).status_code == 404
    assert settle(api, [{"receivable_id": owed}], credit_id=credit["id"]).status_code == 404
    assert api.delete(f"{URL}/credits/{credit['id']}", headers=WEB).status_code == 404
