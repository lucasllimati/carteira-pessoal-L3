"""Limpar os vínculos de um mês: só a ligação sai, o resto do lançamento fica."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_entries_routes import read
from test_finance_reconciliation_routes import WEB, category, flow, link, sign_up, spend

pytestmark = pytest.mark.integration

MONTH = "2026-11"


def counts(api: TestClient, month: str = MONTH) -> dict[str, int]:
    found = api.get(f"/finance/month-links?month={month}", headers=WEB)
    assert found.status_code == 200, found.text
    return dict(found.json())


def clear(api: TestClient, *kinds: str, month: str = MONTH) -> Any:
    body = {"month": month, "kinds": list(kinds)}
    return api.post("/finance/month-links/clear", json=body, headers=WEB)


def second_account(api: TestClient) -> str:
    body = {
        "name": "Outra",
        "institution": "nubank",
        "kind": "checking",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
    }
    return str(api.post("/finance/accounts", json=body, headers=WEB).json()["id"])


def month_with_links(api: TestClient) -> dict[str, str]:
    account = sign_up(api)
    other = second_account(api)
    ids = {
        "expense": spend(api, account, "-100.00", "Mercado", "Mercado"),
        "refund": spend(api, account, "60.00", "Pix", day="2026-12-02"),
        "out": spend(api, account, "-30.00", "Envio"),
        "into": spend(api, other, "30.00", "Recebido"),
        "taken": spend(api, account, "300.00", "Resgate RDB"),
        "paid": spend(api, account, "-120.00", "Posto", "Transporte"),
        "next": spend(api, account, "-50.00", "Feira", "Mercado", day="2026-12-01"),
    }
    assert link(api, ids["expense"], ids["refund"]).status_code == 201
    pair = {"outgoing": ids["out"], "incoming": ids["into"]}
    assert api.post("/finance/transfers", json=pair, headers=WEB).status_code == 201
    uses = {"expense_ids": [ids["paid"], ids["next"]]}
    url = f"/finance/box-uses/{ids['taken']}"
    assert api.put(url, json=uses, headers=WEB).status_code == 204
    marks = {"tags": ["casa"], "reconciled": True}
    url = f"/finance/transactions/{ids['expense']}/marks"
    assert api.put(url, json=marks, headers=WEB).status_code == 204
    return ids


def test_only_the_links_go_away(api: TestClient) -> None:
    ids = month_with_links(api)
    before = read(api, ids["expense"])["transaction"]
    assert counts(api) == {"refund": 1, "transfer": 1, "money": 2, "checked": 1}

    done = clear(api, "refund", "transfer", "money")

    assert done.status_code == 200, done.text
    assert done.json() == {"cleared": 4}
    assert counts(api) == {"refund": 0, "transfer": 0, "money": 0, "checked": 1}
    after = read(api, ids["expense"])["transaction"]
    assert before["reimbursed"] == "60.00"
    assert after == {**before, "reimbursed": "0.00"}  # categoria, etiqueta e conferido ficam
    assert after["category_id"] == category(api, "Mercado")
    # Dá para refazer do zero.
    assert link(api, ids["expense"], ids["refund"]).status_code == 201


def test_each_kind_goes_alone_and_checked_only_if_asked(api: TestClient) -> None:
    ids = month_with_links(api)
    totals = flow(api, MONTH)

    assert clear(api, "money").json() == {"cleared": 2}
    assert flow(api, MONTH) == totals  # só dizia de onde veio o dinheiro
    assert counts(api) == {"refund": 1, "transfer": 1, "money": 0, "checked": 1}
    assert clear(api, "checked").json() == {"cleared": 1}
    assert read(api, ids["expense"])["transaction"]["reconciled"] is False


def test_another_month_keeps_its_side_of_a_withdrawal(api: TestClient) -> None:
    month_with_links(api)

    # Dezembro só tem uma das duas compras que o resgate de novembro pagou.
    assert counts(api, "2026-12") == {"refund": 1, "transfer": 0, "money": 1, "checked": 0}
    assert clear(api, "money", month="2026-12").json() == {"cleared": 1}
    assert counts(api)["money"] == 1


def test_the_income_chosen_for_an_expense_is_forgotten(api: TestClient) -> None:
    account = sign_up(api)
    income = spend(api, account, "500.00", "Freela", "Salário")
    expense = spend(api, account, "-80.00", "Farmácia", "Saúde")
    url = f"/finance/entries/{expense}/paid-by"
    assert api.put(url, json={"income_id": income}, headers=WEB).status_code == 204
    assert counts(api)["money"] == 1
    assert clear(api, "money").json() == {"cleared": 1}
    assert counts(api)["money"] == 0


def test_nobody_touches_the_links_of_someone_else(api: TestClient) -> None:
    month_with_links(api)
    ana = dict(api.cookies)
    sign_up(api, "bia@example.com")
    assert counts(api) == {"refund": 0, "transfer": 0, "money": 0, "checked": 0}
    assert clear(api, "refund", "transfer", "money", "checked").json() == {"cleared": 0}
    api.cookies.clear()
    api.cookies.update(ana)
    assert counts(api) == {"refund": 1, "transfer": 1, "money": 2, "checked": 1}


def test_a_bad_request_is_refused(api: TestClient) -> None:
    sign_up(api)
    assert clear(api).status_code == 422
    assert clear(api, "tudo").status_code == 422
    assert clear(api, "refund", month="2026-13").status_code == 422
    body = {"month": MONTH, "kinds": ["refund"]}
    assert api.post("/finance/month-links/clear", json=body).status_code == 403
