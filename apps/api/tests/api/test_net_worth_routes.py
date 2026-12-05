"""Evolução do patrimônio: junta carteira, investimentos por valor e contas; isolamento."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 11, 16)


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def history(api: TestClient) -> list[dict[str, str]]:
    return api.get("/net-worth/history", headers=WEB).json()  # type: ignore[no-any-return]


def seed(api: TestClient) -> None:
    holding = {
        "name": "CDB Exemplo",
        "asset_class": "renda_fixa",
        "currency": "BRL",
        "first_entry": {"entry_date": "2026-10-05", "kind": "deposit", "amount": "1000.00"},
    }
    assert api.post("/holdings", json=holding, headers=WEB).status_code == 201
    account = {
        "name": "Conta",
        "institution": "inter",
        "opening_balance": "200.00",
        "opening_date": "2026-10-01",
    }
    created = api.post("/finance/accounts", json=account, headers=WEB)
    assert created.status_code == 201, created.text
    spent = {
        "account_id": created.json()["id"],
        "posted_on": "2026-11-02",
        "amount": "-50.00",
        "description": "Mercado",
    }
    assert api.post("/finance/transactions", json=spent, headers=WEB).status_code == 201


def test_history_adds_holdings_and_accounts_from_the_first_month(api: TestClient) -> None:
    sign_up(api)
    seed(api)

    assert [(p["month"], p["holdings"], p["accounts"], p["total"]) for p in history(api)] == [
        ("2026-10", "1000.00", "200.00", "1200.00"),
        ("2026-11", "1000.00", "150.00", "1150.00"),
    ]


def test_another_person_gets_nothing_of_mine(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    seed(api)
    sign_up(api, "bia@example.com")

    assert history(api) == []


def test_history_needs_session_and_web_header(api: TestClient) -> None:
    assert api.get("/net-worth/history", headers=WEB).status_code == 401
    sign_up(api)

    assert api.get("/net-worth/history").status_code == 403
