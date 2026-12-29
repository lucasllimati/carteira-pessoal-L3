"""Repetidos que já entraram: acha, apaga guardando o que a pessoa disse, e isola (banco real)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, category, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/duplicates"


def pairs(api: TestClient) -> Any:
    done = api.get(URL, params={"month": "2026-11"}, headers=WEB)
    assert done.status_code == 200, done.text
    return done.json()


def answer(api: TestClient, what: str, keep: str, drop: str) -> int:
    body = {"keep_id": keep, "drop_id": drop}
    return api.post(f"{URL}/{what}", json=body, headers=WEB).status_code


def entries(api: TestClient) -> Any:
    return api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB).json()


def test_the_kept_one_gets_what_only_the_other_had(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-50.00", "MERCADO QA")
    spend(api, account, "-50.00", "MERCADO QA", "Mercado")
    [found] = pairs(api)
    keep, drop = found["keep"]["id"], found["drop"]["id"]
    assert answer(api, "drop", drop, keep) == 409  # trocados: não é o par que a tela mostrou
    assert answer(api, "drop", keep, drop) == 204
    [left] = entries(api)
    assert (left["id"], left["category_id"]) == (keep, category(api, "Mercado"))
    assert pairs(api) == []


def test_different_ones_stay_and_the_warning_is_gone(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-8.00", "CAFE QA")
    spend(api, account, "-8.00", "CAFE QA")
    [found] = pairs(api)
    assert answer(api, "keep", found["keep"]["id"], found["drop"]["id"]) == 204
    assert pairs(api) == []
    assert [item["reconciled"] for item in entries(api)] == [True, True]


def test_someone_elses_pair_is_not_found(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-50.00", "MERCADO QA")
    spend(api, account, "-50.00", "MERCADO QA")
    [found] = pairs(api)
    sign_up(api, "bia@example.com")
    assert pairs(api) == []
    for what in ("drop", "keep"):
        assert answer(api, what, found["keep"]["id"], found["drop"]["id"]) == 404
