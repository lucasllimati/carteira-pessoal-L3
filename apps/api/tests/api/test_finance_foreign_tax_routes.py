"""IOF junto da compra no exterior: aceitar, recusar e isolamento (banco real)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, category, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/foreign-tax"


def found(api: TestClient) -> Any:
    done = api.get(URL, params={"month": "2026-11"}, headers=WEB)
    assert done.status_code == 200, done.text
    return done.json()


def answer(api: TestClient, key: str, *, together: bool) -> int:
    body = {"month": "2026-11", "tax_id": key, "together": together}
    return api.post(URL, json=body, headers=WEB).status_code


def test_the_tax_gets_the_category_and_the_name_of_the_purchase(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-100.00", "LOJA QA", "Mercado")
    iof = spend(api, account, "-3.50", "IOF COMPRA INTERNACIONAL")
    [one] = found(api)
    assert (one["tax"]["id"], one["purchase"]["amount"]) == (iof, "-100.00")
    assert answer(api, iof, together=True) == 204
    rows = api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB).json()
    row = next(item for item in rows if item["id"] == iof)
    assert (row["title"], row["category_id"]) == ("IOF de LOJA QA", category(api, "Mercado"))
    assert found(api) == []
    assert answer(api, iof, together=True) == 409


def test_not_this_one_and_someone_elses(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-100.00", "LOJA QA")
    iof = spend(api, account, "-3.50", "IOF COMPRA INTERNACIONAL")
    sign_up(api, "bia@example.com")
    assert found(api) == []
    assert answer(api, iof, together=False) == 409
    login = {"email": "ana@example.com", "password": "cavalo bateria grampo correto"}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert answer(api, iof, together=False) == 204
    assert found(api) == []
