"""Gasto fora do padrão: aviso, "está certo", o que fica fora e isolamento."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from carteira.domain.calendar import YearMonth

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
NOW = YearMonth.from_date(datetime.now(ZoneInfo("America/Sao_Paulo")).date())


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, currency: str = "BRL") -> str:
    body = {
        "name": f"Conta {currency}",
        "institution": "inter",
        "currency": currency,
        "opening_date": str(NOW.shift(-13).first_day()),
    }
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(
    api: TestClient,
    account_id: str,
    category: str,
    back: int,
    amount: str,
    *,
    description: str = "LOJA",
) -> str:
    body = {
        "account_id": account_id,
        "posted_on": str(NOW.shift(-back).first_day()),
        "amount": amount,
        "description": description,
        "category_id": category,
    }
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def unusual(api: TestClient, month: YearMonth = NOW) -> list[dict[str, object]]:
    response = api.get(f"/finance/unusual?month={month}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_warns_about_a_spending_far_above_the_category(api: TestClient) -> None:
    sign_up(api)
    mine, food = account(api), categories(api)["Alimentação"]
    for back in range(1, 6):
        spend(api, mine, food, back, "-100.00")
    spend(api, mine, food, 0, "-299.99")
    key = spend(api, mine, food, 0, "-900.00", description="FESTA")

    assert unusual(api) == [
        {
            "id": key,
            "posted_on": str(NOW.first_day()),
            "description": "FESTA",
            "category_id": food,
            "amount": "900.00",
            "usual": "100.00",
            "tags": [],
        }
    ]
    assert unusual(api, NOW.shift(-1)) == []


def test_checked_spending_is_not_shown_again(api: TestClient) -> None:
    sign_up(api)
    mine, food = account(api), categories(api)["Alimentação"]
    for back in range(1, 6):
        spend(api, mine, food, back, "-100.00")
    key = spend(api, mine, food, 0, "-900.00")
    assert len(unusual(api)) == 1

    response = api.put(
        f"/finance/transactions/{key}/marks", json={"tags": [], "reconciled": True}, headers=WEB
    )

    assert response.status_code == 204, response.text
    assert unusual(api) == []


def test_other_people_other_currencies_and_new_categories_stay_out(api: TestClient) -> None:
    sign_up(api)
    mine, dollars, names = account(api), account(api, "USD"), categories(api)
    food = names["Alimentação"]
    for back in range(1, 6):
        spend(api, mine, food, back, "-100.00")
        spend(api, dollars, food, back, "-100.00")
    spend(api, dollars, food, 0, "-900.00")
    spend(api, mine, names["Moradia"], 0, "-900.00")
    assert unusual(api) == []
    spend(api, mine, food, 0, "-900.00")
    assert len(unusual(api)) == 1

    sign_up(api, "bia@example.com")

    assert unusual(api) == []


def test_needs_a_session_and_a_valid_month(api: TestClient) -> None:
    assert api.get(f"/finance/unusual?month={NOW}", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/finance/unusual?month=2026-13", headers=WEB).status_code == 422
