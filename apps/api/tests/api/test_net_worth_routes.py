"""Evolução do patrimônio: junta carteira, investimentos por valor e contas; isolamento."""

import uuid
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.report_gate import ReportGate, get_net_worth_gate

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


def test_entries_before_the_opening_balance_do_not_count(api: TestClient) -> None:
    sign_up(api)
    seed(api)
    account = api.get("/finance/accounts", headers=WEB).json()[0]["id"]
    older = {
        "account_id": account,
        "posted_on": "2026-09-10",
        "amount": "-999.00",
        "description": "Antes do saldo inicial",
    }
    assert api.post("/finance/transactions", json=older, headers=WEB).status_code == 201

    assert [(p["month"], p["accounts"]) for p in history(api)] == [
        ("2026-10", "200.00"),
        ("2026-11", "150.00"),
    ]


def test_holdings_follow_the_portfolio_in_use_and_accounts_the_person(api: TestClient) -> None:
    sign_up(api)
    seed(api)
    created = api.post("/portfolios", json={"name": "Outra"}, headers=WEB)
    assert created.status_code == 201, created.text
    other = {**WEB, "X-Carteira-Portfolio": str(created.json()["id"])}

    points = api.get("/net-worth/history", headers=other).json()

    assert [(p["holdings"], p["accounts"]) for p in points] == [
        ("0.00", "200.00"),
        ("0.00", "150.00"),
    ]


def test_a_foreign_portfolio_is_not_found(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    mine = api.get("/portfolios", headers=WEB).json()[0]["id"]
    sign_up(api, "bia@example.com")

    response = api.get("/net-worth/history", headers={**WEB, "X-Carteira-Portfolio": mine})

    assert response.status_code == 404


def test_the_history_is_refused_while_the_server_is_busy(api: TestClient) -> None:
    sign_up(api)
    gate = ReportGate(total=1, wait_seconds=0)
    api.app.dependency_overrides[get_net_worth_gate] = lambda: gate  # type: ignore[attr-defined]

    with gate.slot(uuid.UUID(int=0)):  # a única vaga do processo está ocupada
        response = api.get("/net-worth/history", headers=WEB)
    api.app.dependency_overrides.pop(get_net_worth_gate)  # type: ignore[attr-defined]

    assert response.status_code == 503


def test_card_purchases_before_the_opening_date_weigh_on_the_history(api: TestClient) -> None:
    sign_up(api)
    seed(api)
    card = {
        "name": "Cartão",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
        "closing_day": 10,
        "due_day": 17,
    }
    card_id = api.post("/finance/accounts", json=card, headers=WEB).json()["id"]
    older = {
        "account_id": card_id,
        "posted_on": "2026-10-20",
        "amount": "-300.00",
        "description": "Compra antes do saldo inicial",
    }
    assert api.post("/finance/transactions", json=older, headers=WEB).status_code == 201

    assert [(p["month"], p["cards"]) for p in history(api)] == [
        ("2026-10", "-300.00"),
        ("2026-11", "-300.00"),
    ]


def test_history_reaches_the_same_month_of_last_year(api: TestClient) -> None:
    sign_up(api)
    account = {
        "name": "Conta",
        "institution": "inter",
        "opening_balance": "200.00",
        "opening_date": "2024-01-01",
    }
    assert api.post("/finance/accounts", json=account, headers=WEB).status_code == 201

    months = [p["month"] for p in history(api)]

    assert (len(months), months[0], months[-1]) == (13, "2025-11", "2026-11")
