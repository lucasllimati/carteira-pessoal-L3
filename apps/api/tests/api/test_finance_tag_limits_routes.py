"""Teto por etiqueta: período, estorno, troca do teto e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/finance/tag-limits"


def login_as(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def account(api: TestClient) -> str:
    body = {
        "name": "Conta",
        "institution": "nubank",
        "kind": "checking",
        "opening_balance": "0.00",
        "opening_date": "2026-01-01",
    }
    return str(api.post("/finance/accounts", json=body, headers=WEB).json()["id"])


def tagged(api: TestClient, account_id: str, day: str, amount: str, tag: str) -> None:
    body = {
        "account_id": account_id,
        "posted_on": day,
        "amount": amount,
        "description": f"{day} {amount}",
    }
    row = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    marks = {"tags": [tag], "reconciled": False}
    done = api.put(f"/finance/transactions/{row}/marks", json=marks, headers=WEB)
    assert done.status_code == 204, done.text


def save(api: TestClient, tag: str, amount: str, **dates: str) -> Any:
    return api.put(URL, json={"tag": tag, "amount": amount, **dates}, headers=WEB)


def limits(api: TestClient) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = api.get(URL, headers=WEB).json()
    return found


def test_only_the_period_counts_and_a_refund_gives_back(api: TestClient) -> None:
    login_as(api)
    own = account(api)
    tagged(api, own, "2026-06-30", "-500.00", "Viagem")
    tagged(api, own, "2026-07-01", "-900.00", "viagem")
    tagged(api, own, "2026-07-10", "100.00", "Viagem")
    tagged(api, own, "2026-07-10", "-70.00", "Obra")

    dates = {"starts_on": "2026-07-01", "ends_on": "2026-07-31"}
    assert save(api, "VIAGEM", "1000.00", **dates).status_code == 204
    [item] = limits(api)
    assert (item["spent"], item["left"]) == ("800.00", "200.00")

    # Sem datas conta tudo; o teto da mesma etiqueta é trocado, não repetido.
    assert save(api, "Viagem", "1000.00").status_code == 204
    [item] = limits(api)
    assert (item["spent"], item["left"], item["starts_on"]) == ("1300.00", "-300.00", None)


def test_invalid_limits_are_refused(api: TestClient) -> None:
    login_as(api)
    assert save(api, "Viagem", "0.00").status_code == 422
    assert save(api, "conta 12345-6", "10.00").status_code == 422
    dates = {"starts_on": "2026-08-01", "ends_on": "2026-07-01"}
    assert save(api, "Viagem", "10.00", **dates).status_code == 422
    assert limits(api) == []


def test_limits_are_isolated(api: TestClient) -> None:
    login_as(api)
    save(api, "Viagem", "1000.00")
    row = limits(api)[0]["id"]
    ana = dict(api.cookies)

    login_as(api, "bia@example.com")
    assert limits(api) == []
    assert api.delete(f"{URL}/{row}", headers=WEB).status_code == 404

    api.cookies.clear()
    api.cookies.update(ana)
    assert api.delete(f"{URL}/{row}", headers=WEB).status_code == 204
    assert limits(api) == []
