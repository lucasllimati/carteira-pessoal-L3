"""Saldo do FGTS: o mais novo de cada empregador, fora do patrimônio, e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def login_as(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def save(api: TestClient, employer: str, day: str, balance: str) -> Any:
    body = {"employer": employer, "on_date": day, "balance": balance}
    return api.put("/fgts", json=body, headers=WEB)


def fgts(api: TestClient) -> Any:
    return api.get("/fgts", headers=WEB).json()


def test_total_uses_the_latest_balance_of_each_employer(api: TestClient) -> None:
    login_as(api)
    assert save(api, "Acme", "2026-01-31", "1000.00").status_code == 204
    assert save(api, "acme", "2026-06-30", "1500.00").status_code == 204
    assert save(api, "Beta", "2026-03-31", "200.00").status_code == 204
    assert save(api, "Beta", "2026-03-31", "250.00").status_code == 204

    found = fgts(api)

    assert found["total"] == "1750.00"
    assert [(b["employer"], b["balance"]) for b in found["balances"]] == [
        ("Acme", "1500.00"),
        ("Acme", "1000.00"),
        ("Beta", "250.00"),
    ]
    assert api.get("/net-worth", headers=WEB).text.count("1750.00") == 0


@pytest.mark.parametrize(
    ("employer", "day", "balance"),
    [
        ("Acme", "2099-01-01", "10.00"),
        ("PIS 123.45678.90-1", "2026-01-31", "10.00"),
        ("   ", "2026-01-31", "10.00"),
        ("Acme", "2026-01-31", "-1.00"),
    ],
)
def test_invalid_balances_are_refused(
    api: TestClient, employer: str, day: str, balance: str
) -> None:
    login_as(api)
    assert save(api, employer, day, balance).status_code == 422
    assert fgts(api) == {"total": "0.00", "balances": []}


def test_balances_are_isolated(api: TestClient) -> None:
    login_as(api)
    save(api, "Acme", "2026-01-31", "1000.00")
    row = fgts(api)["balances"][0]["id"]
    ana = dict(api.cookies)

    login_as(api, "bia@example.com")
    assert fgts(api)["balances"] == []
    assert api.delete(f"/fgts/{row}", headers=WEB).status_code == 404

    api.cookies.clear()
    api.cookies.update(ana)
    assert api.delete(f"/fgts/{row}", headers=WEB).status_code == 204
    assert fgts(api)["balances"] == []
