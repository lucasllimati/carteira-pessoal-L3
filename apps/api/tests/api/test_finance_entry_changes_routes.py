"""Histórico do lançamento: o gatilho anota, a leitura junta e isola (banco real)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_finance_reconciliation_routes import PASSWORD, WEB, category, sign_up, spend

pytestmark = pytest.mark.integration


def changes(api: TestClient, key: str) -> Any:
    done = api.get(f"/finance/transactions/{key}/changes", headers=WEB)
    assert done.status_code == 200, done.text
    return done.json()


def categorize(api: TestClient, key: str, body: dict[str, object]) -> None:
    done = api.patch(f"/finance/transactions/{key}", json=body, headers=WEB)
    assert done.status_code == 204, done.text


def test_the_category_is_told_by_name_and_the_note_only_says_it_changed(api: TestClient) -> None:
    key = spend(api, sign_up(api), "-50.00", "MERCADO QA", "Mercado")
    assert changes(api, key) == []
    food = category(api, "Mercado")
    note = {"category_id": food, "note": "segredo", "change_note": True}
    categorize(api, key, note)
    categorize(api, key, note)  # a mesma observação não é outra mudança
    [one] = changes(api, key)
    assert (one["field"], one["before"], one["after"]) == ("note", None, None)
    other = next(
        c
        for c in api.get("/finance/categories", headers=WEB).json()
        if c["id"] != food and c["kind"] == "expense"
    )
    categorize(api, key, {"category_id": other["id"]})
    newest = changes(api, key)[0]
    assert (newest["field"], newest["before"], newest["after"]) == (
        "category_id",
        "Mercado",
        other["name"],
    )
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)
    assert exported.status_code == 200
    assert len(exported.json()["finance"]["entry_changes"]) == 2


def test_key_rotation_leaves_no_line(api: TestClient, engine: Engine) -> None:
    key = spend(api, sign_up(api), "-50.00", "MERCADO QA")
    with engine.begin() as db:
        db.execute(text("SELECT set_config('carteira.quiet', 'on', true)"))
        db.execute(text("UPDATE finance_transactions SET note = 'x'::bytea"))
    assert changes(api, key) == []
    with engine.begin() as db:
        db.execute(text("UPDATE finance_transactions SET amount = -51"))
    assert [one["field"] for one in changes(api, key)] == ["amount"]


def test_someone_elses_history_is_not_found(api: TestClient) -> None:
    key = spend(api, sign_up(api), "-50.00", "MERCADO QA")
    sign_up(api, "bia@example.com")
    assert api.get(f"/finance/transactions/{key}/changes", headers=WEB).status_code == 404
