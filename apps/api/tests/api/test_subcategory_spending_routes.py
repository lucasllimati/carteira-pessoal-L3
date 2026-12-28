"""Gasto por subcategoria, para os relatórios do mês e do ano."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_history_routes import WEB, account, categories, sign_up

pytestmark = pytest.mark.integration

URL = "/finance/subcategory-spending"


def _entry(api: TestClient, bank: str, day: str, amount: str, sub: tuple[str, str | None]) -> None:
    body = {
        "base": {"account_id": bank, "posted_on": day, "amount": amount, "description": "Loja"},
        "category_id": sub[0],
        "subcategory_id": sub[1],
    }
    response = api.post("/finance/entries", json=body, headers=WEB)
    assert response.status_code == 201, response.text


def _sub(api: TestClient, category: str, name: str) -> str:
    body = {"category_id": category, "name": name}
    response = api.post("/finance/subcategories", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _get(api: TestClient, **params: str) -> list[dict[str, Any]]:
    response = api.get(URL, params=params, headers=WEB)
    assert response.status_code == 200, response.text
    rows: list[dict[str, Any]] = response.json()
    return rows


def test_sums_each_subcategory_with_refunds_and_keeps_to_the_period(api: TestClient) -> None:
    sign_up(api)
    bank, health = account(api), categories(api)["Saúde"]
    pharmacy, dentist = _sub(api, health, "Farmácia QA"), _sub(api, health, "Dentista QA")
    _entry(api, bank, "2026-10-05", "-70.00", (health, pharmacy))
    _entry(api, bank, "2026-11-05", "-50.00", (health, pharmacy))
    _entry(api, bank, "2026-11-06", "10.00", (health, pharmacy))  # estorno
    _entry(api, bank, "2026-11-07", "-90.00", (health, dentist))
    _entry(api, bank, "2026-11-08", "-15.00", (health, None))  # sem subcategoria

    row = {"category_id": health}
    assert _get(api, month="2026-11") == [
        {**row, "subcategory_id": dentist, "total": "90.00"},
        {**row, "subcategory_id": pharmacy, "total": "40.00"},
    ]
    assert _get(api, month="2026-11", since="2026-01") == [
        {**row, "subcategory_id": pharmacy, "total": "110.00"},
        {**row, "subcategory_id": dentist, "total": "90.00"},
    ]


def test_each_person_sees_only_their_own(api: TestClient) -> None:
    sign_up(api)
    health = categories(api)["Saúde"]
    _entry(api, account(api), "2026-11-05", "-50.00", (health, _sub(api, health, "Farmácia QA")))
    sign_up(api, "bia@example.com")

    assert _get(api, month="2026-11") == []


def test_refuses_a_period_longer_than_a_year_or_backwards(api: TestClient) -> None:
    sign_up(api)

    for since in ("2025-11", "2026-12"):
        params = {"month": "2026-11", "since": since}
        assert api.get(URL, params=params, headers=WEB).status_code == 422
