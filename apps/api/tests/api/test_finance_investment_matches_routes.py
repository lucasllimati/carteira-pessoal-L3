"""Provento, aporte e DARF contra o banco: acha, confirma e isola (banco real)."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_darf_payments import february, import_sale
from test_finance_reconciliation_routes import PASSWORD, WEB, sign_up, spend

from carteira.api.deps import today

pytestmark = pytest.mark.integration

URL = "/finance/investment-matches"


@pytest.fixture
def on_day(api: TestClient) -> Iterator[list[date]]:
    day = [date(2026, 3, 25)]
    api.app.dependency_overrides[today] = lambda: day[0]  # type: ignore[attr-defined]
    yield day
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def found(api: TestClient, month: str) -> Any:
    done = api.get(URL, params={"month": month}, headers=WEB)
    assert done.status_code == 200, done.text
    return done.json()


def accept(api: TestClient, month: str, *ids: str) -> int:
    body = {"month": month, "transaction_ids": ids}
    return api.post(f"{URL}/accept", json=body, headers=WEB).status_code


def entry(api: TestClient, key: str, month: str) -> Any:
    rows = api.get("/finance/transactions", params={"month": month}, headers=WEB).json()
    items = rows["items"] if isinstance(rows, dict) else rows
    return next(item for item in items if item["id"] == key)


def test_the_income_is_found_and_confirmed(api: TestClient, on_day: list[date]) -> None:
    account = sign_up(api)
    body = {
        "ticker": "ITSA4",
        "kind": "dividendo",
        "pay_date": "2026-03-10",
        "amount": "12.34",
        "currency": "BRL",
    }
    done = api.post("/income", json=body, headers=WEB)
    assert done.status_code == 201, done.text
    assert found(api, "2026-03")["incomes"][0]["entry"] is None

    key = spend(api, account, "12.34", "CREDITO", day="2026-03-11")
    [one] = found(api, "2026-03")["incomes"]
    assert (one["ticker"], one["entry"]["id"]) == ("ITSA4", key)
    assert accept(api, "2026-03", key) == 204
    row = entry(api, key, "2026-03")
    assert (row["title"], row["reconciled"]) == ("Proventos de ITSA4", True)
    assert row["category_id"] is not None


def test_the_first_ok_of_someone_without_categories(api: TestClient, on_day: list[date]) -> None:
    """Quem nunca abriu Finanças ainda não tem as categorias padrão."""
    api.cookies.clear()
    person = {"email": "nova@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=person, headers=WEB).status_code == 201
    account = {"name": "Conta", "institution": "nubank", "opening_date": "2026-01-01"}
    account_id = api.post("/finance/accounts", json=account, headers=WEB).json()["id"]
    income = {"ticker": "ITSA4", "kind": "dividendo", "pay_date": "2026-03-10"}
    income |= {"amount": "12.34", "currency": "BRL"}
    assert api.post("/income", json=income, headers=WEB).status_code == 201
    row = {"account_id": account_id, "posted_on": "2026-03-10", "amount": "12.34"}
    row |= {"description": "CREDITO"}
    key = api.post("/finance/transactions", json=row, headers=WEB).json()["id"]
    assert accept(api, "2026-03", key) == 204


def test_the_open_darf_is_paid_by_the_entry(api: TestClient, on_day: list[date]) -> None:
    account = sign_up(api)
    import_sale(api)
    key = spend(api, account, "-898.20", "PAGAMENTO RFB", day="2026-03-20")
    [one] = found(api, "2026-03")["darfs"]
    assert (one["period"], one["paid_on"], one["entry"]["id"]) == ("2026-02", None, key)
    assert february(api)["status"] == "due"
    assert accept(api, "2026-03", key) == 204
    assert february(api)["status"] == "paid"
    assert found(api, "2026-03")["darfs"][0]["paid_on"] == "2026-03-20"


def test_what_went_to_the_broker(api: TestClient, on_day: list[date]) -> None:
    account = sign_up(api)
    key = spend(api, account, "-500.00", "PIX XP INVESTIMENTOS CCTVM", day="2026-03-05")
    before = found(api, "2026-03")
    assert ([e["id"] for e in before["to_confirm"]], before["sent"]) == ([key], "0.00")
    assert accept(api, "2026-03", key) == 204
    after = found(api, "2026-03")
    assert (after["to_confirm"], after["sent"], after["invested"]) == ([], "500.00", "0.00")


def test_only_pairs_and_only_mine(api: TestClient, on_day: list[date]) -> None:
    account = sign_up(api)
    broker = spend(api, account, "-500.00", "PIX XP INVESTIMENTOS", day="2026-03-05")
    lunch = spend(api, account, "-30.00", "Almoço", day="2026-03-05")
    assert accept(api, "2026-03", broker, lunch) == 409
    assert entry(api, broker, "2026-03")["category_id"] is None  # nenhum mudou

    api.cookies.clear()
    sign_up(api, "outra@example.com")
    assert found(api, "2026-03")["to_confirm"] == []
    assert accept(api, "2026-03", broker) == 409
