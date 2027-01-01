"""Saldo e fechamento: conferir com o banco, achar a diferença, ajustar, fechar e isolamento."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import PASSWORD, WEB, category, flow, sign_up, spend

from carteira.api.deps import today

pytestmark = pytest.mark.integration

URL = "/finance/closing"
NOV = "2026-11"


@pytest.fixture(autouse=True)
def december(api: TestClient) -> Any:
    """Novembro já acabou; dezembro está em curso."""
    api.app.dependency_overrides[today] = lambda: date(2026, 12, 20)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def closing(api: TestClient, month: str = NOV) -> Any:
    found = api.get(f"{URL}?month={month}", headers=WEB)
    assert found.status_code == 200, found.text
    return found.json()


def check(api: TestClient, account: str, balance: str, month: str = NOV) -> Any:
    body = {"month": month, "balance": balance}
    return api.put(f"{URL}/accounts/{account}/balance", json=body, headers=WEB)


def test_the_balance_day_by_day_with_what_came_in_and_went_out(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "100.00", "Antes", day="2026-10-05")
    spend(api, account, "1000.00", "Salario", day="2026-11-05")
    spend(api, account, "-300.00", "Mercado", day="2026-11-05")
    spend(api, account, "-50.00", "Padaria", day="2026-11-30")
    spend(api, account, "-9.00", "Depois", day="2026-12-01")

    [item] = closing(api)["accounts"]
    assert (item["starting"], item["balance"], len(item["days"])) == ("100.00", "750.00", 30)
    assert item["days"][3]["balance"] == "100.00"
    assert item["days"][4] == {
        "day": "2026-11-05",
        "came_in": "1000.00",
        "went_out": "300.00",
        "balance": "800.00",
    }
    current = closing(api, "2026-12")
    assert (current["as_of"], current["over"], len(current["accounts"][0]["days"])) == (
        "2026-12-20",
        False,
        20,
    )


def test_a_difference_points_at_the_entry_typed_twice(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "350.00", "Pix Ana")
    twice = spend(api, account, "350.00", "Pix da Ana", day="2026-11-11")
    assert check(api, account, "350.00").status_code == 204

    [item] = closing(api)["accounts"]
    assert (item["bank_balance"], item["difference"]) == ("350.00", "350.00")
    first = item["causes"][0]
    assert (first["kind"], first["explains"], len(first["entries"])) == ("duplicate", True, 2)
    assert item["causes"][-1]["kind"] == "opening"

    assert api.delete(f"/finance/transactions/{twice}", headers=WEB).status_code == 204
    found = closing(api)
    assert (found["accounts"][0]["difference"], found["ready"]) == ("0.00", True)


def test_the_adjustment_fixes_the_balance_and_is_not_income_or_spending(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "1000.00", "Salario", "Salário")
    before = flow(api)
    assert (
        api.post(
            f"{URL}/accounts/{account}/adjustment", json={"month": NOV}, headers=WEB
        ).status_code
        == 409
    )  # sem dizer quanto há no banco
    check(api, account, "0.00")

    done = api.post(f"{URL}/accounts/{account}/adjustment", json={"month": NOV}, headers=WEB)
    assert done.status_code == 201, done.text
    [item] = closing(api)["accounts"]
    assert (item["balance"], item["difference"]) == ("0.00", "0.00")
    assert flow(api) == before
    moved = api.get(f"/finance/moved?month={NOV}", headers=WEB).json()
    assert moved["categories"] == []  # ajuste não é dinheiro guardado
    assert closing(api)["pending"] == 0
    again = api.post(f"{URL}/accounts/{account}/adjustment", json={"month": NOV}, headers=WEB)
    assert again.status_code == 409


def test_the_adjustment_category_stays_out_of_the_totals(api: TestClient) -> None:
    account = sign_up(api)
    check(api, account, "10.00")
    api.post(f"{URL}/accounts/{account}/adjustment", json={"month": NOV}, headers=WEB)
    mine = category(api, "Ajuste de saldo")
    assert api.delete(f"/finance/categories/{mine}", headers=WEB).status_code == 409


def test_a_closed_month_protects_the_balance_but_not_the_labels(api: TestClient) -> None:
    account = sign_up(api)
    entry = spend(api, account, "500.00", "Pix")
    assert api.put(f"{URL}/{NOV}", headers=WEB).status_code == 409  # saldo não conferido
    check(api, account, "500.00")
    assert api.put(f"{URL}/{NOV}", headers=WEB).status_code == 204
    found = closing(api)
    assert (found["closed"], found["last_closed"], found["pending"]) == (True, NOV, 1)

    body = {
        "account_id": account,
        "posted_on": "2026-11-20",
        "amount": "-1.00",
        "description": "Novo",
    }
    refused = api.post("/finance/transactions", json=body, headers=WEB)
    assert (refused.status_code, "Novembro de 2026 está fechado" in refused.text) == (409, True)
    # Nem trazer um de fora para dentro do mês, nem apagar ou reconferir.
    outside = spend(api, account, "-1.00", "Fora", day="2026-12-02")
    moved = api.put(f"/finance/transactions/{outside}", json=body, headers=WEB)
    assert moved.status_code == 409
    assert api.delete(f"/finance/transactions/{entry}", headers=WEB).status_code == 409
    assert check(api, account, "1.00").status_code == 409
    card = api.post(
        "/finance/accounts",
        json={
            "name": "Cartão",
            "institution": "nubank",
            "kind": "credit_card",
            "opening_balance": "0.00",
            "opening_date": "2026-03-01",
            "closing_day": 5,
            "due_day": 12,
        },
        headers=WEB,
    )
    assert card.status_code == 201, card.text
    invoice = {"from_account_id": account, "amount": "9.00", "posted_on": "2026-11-15"}
    paid = api.post(f"/finance/cards/{card.json()['id']}/payments", json=invoice, headers=WEB)
    assert (paid.status_code, "está fechado" in paid.text) == (409, True)
    # O nome e a categoria não mexem no saldo.
    chosen = {"category_id": category(api, "Salário")}
    changed = api.patch(f"/finance/transactions/{entry}", json=chosen, headers=WEB)
    assert changed.status_code == 204, changed.text

    assert api.delete(f"{URL}/{NOV}", headers=WEB).status_code == 204
    assert api.delete(f"/finance/transactions/{entry}", headers=WEB).status_code == 204
    assert api.delete(f"{URL}/{NOV}", headers=WEB).status_code == 404


def test_the_search_starts_after_the_last_good_check(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "70.00", "Outubro", day="2026-10-10")
    check(api, account, "70.00", "2026-10")
    spend(api, account, "70.00", "Novembro")
    check(api, account, "70.00")
    [item] = closing(api)["accounts"]
    [cause] = item["causes"]  # nem o de outubro nem o saldo inicial
    assert (cause["kind"], cause["entries"][0]["description"]) == ("only_by_hand", "Novembro")


def test_the_running_month_can_be_checked_but_not_closed(api: TestClient) -> None:
    account = sign_up(api)
    assert check(api, account, "0.00", "2026-12").status_code == 204
    assert closing(api, "2026-12")["ready"] is False
    assert api.put(f"{URL}/2026-12", headers=WEB).status_code == 409
    assert api.get(f"{URL}?month=2027-01", headers=WEB).status_code == 422
    assert api.get(f"{URL}?month=2026-13", headers=WEB).status_code == 422


def test_other_people_never_see_or_change_it(api: TestClient) -> None:
    account = sign_up(api)
    check(api, account, "0.00")
    api.put(f"{URL}/{NOV}", headers=WEB)
    sign_up(api, "bia@example.com")
    assert check(api, account, "5.00").status_code == 404
    body = {"month": NOV}
    path = f"{URL}/accounts/{account}/adjustment"
    assert api.post(path, json=body, headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{NOV}", headers=WEB).status_code == 404
    found = closing(api)
    assert (found["closed"], [a["bank_balance"] for a in found["accounts"]]) == (False, [None])
    api.cookies.clear()
    assert api.get(f"{URL}?month={NOV}", headers=WEB).status_code == 401


def test_the_export_has_the_checks_and_the_closed_months(api: TestClient) -> None:
    account = sign_up(api)
    check(api, account, "0.00")
    api.put(f"{URL}/{NOV}", headers=WEB)
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["finance"]["closed_months"] == [NOV]
    assert exported["finance"]["balance_checks"] == [
        {"account_id": account, "checked_on": "2026-11-30", "balance": "0.00"}
    ]


def test_the_money_ahead_never_counts_on_what_others_owe(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "100.00", "Pix", day="2026-12-10")
    spend(api, account, "-30.00", "Agendado", day="2026-12-22")
    bill = {
        "account_id": account,
        "description": "Aluguel",
        "amount": "-150.00",
        "day": 28,
        "every_months": 1,
        "start": "2026-12",
        "end": None,
        "category_id": None,
    }
    assert api.post("/finance/recurring", json=bill, headers=WEB).status_code == 201
    loan = {"who": "Bia", "amount": "500.00", "remind_on": "2026-12-21"}
    assert api.post("/finance/receivables", json=loan, headers=WEB).status_code == 201

    found = api.get(f"{URL}/ahead", headers=WEB).json()
    assert (found["start"], found["short_on"], found["owed"]) == ("100.00", "2026-12-28", "500.00")
    # Dois aluguéis cabem na janela (28/12 e 28/01).
    assert found["missing"] == "230.00"
    busy = {d["day"]: [i["name"] for i in d["items"]] for d in found["days"] if d["items"]}
    assert busy == {
        "2026-12-22": ["Agendado"],
        "2026-12-28": ["Aluguel"],
        "2027-01-28": ["Aluguel"],
    }
    longer = api.get(f"{URL}/ahead?days=90", headers=WEB).json()
    assert len(longer["days"]) == 91
    assert sum(len(d["items"]) for d in longer["days"]) > 3
    assert api.get(f"{URL}/ahead?days=181", headers=WEB).status_code == 422
    api.cookies.clear()
    assert api.get(f"{URL}/ahead", headers=WEB).status_code == 401
