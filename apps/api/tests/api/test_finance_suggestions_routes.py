"""Sugestões pelo histórico (Finanças): gastos que voltam, regras, isolamento e trava."""

from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.domain.calendar import YearMonth

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 12, 2)
NOW = YearMonth.from_date(TODAY)


@pytest.fixture(autouse=True)
def _fixed_today(api: TestClient) -> object:
    api.app.dependency_overrides[today] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient) -> str:
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2024-01-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(api: TestClient, account_id: str, month: YearMonth, amount: str, text: str) -> str:
    body = {
        "account_id": account_id,
        "posted_on": f"{month}-01",
        "amount": amount,
        "description": text,
    }
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def suggestions(api: TestClient) -> dict[str, list[dict[str, object]]]:
    response = api.get("/finance/suggestions", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_monthly_charge_is_suggested_as_a_forecast(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = categories(api)["Lazer"]
    for i in range(4):
        tx = spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM")
        api.patch(f"/finance/transactions/{tx}", json={"category_id": fun}, headers=WEB)

    [found] = suggestions(api)["recurring"]

    assert found == {
        "pattern": "NETFLIX.COM",
        "category_id": fun,
        "amount": "55.90",
        "every_months": 1,
        "last": str(NOW),
        "next": str(NOW.shift(1)),
        "count": 4,
    }


def test_a_forecast_that_covers_it_removes_the_suggestion(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    fun = categories(api)["Lazer"]
    for i in range(3):
        tx = spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM")
        api.patch(f"/finance/transactions/{tx}", json={"category_id": fun}, headers=WEB)
    body = {
        "name": "Netflix",
        "category_id": fun,
        "amount": "55.90",
        "start": str(NOW),
        "every_months": 1,
    }
    assert api.post("/finance/forecasts", json=body, headers=WEB).status_code == 201

    assert suggestions(api)["recurring"] == []


def test_a_repeated_text_without_a_rule_is_suggested_as_a_rule(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    for i in range(3):
        spend(api, bank, NOW.shift(-i), f"-{20 + i}.00", "UBER TRIP")

    rules = suggestions(api)["rules"]

    assert rules == [{"pattern": "UBER TRIP", "category_id": None, "count": 3}]


def test_another_person_sees_nothing_of_my_history(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    bank = account(api)
    for i in range(3):
        spend(api, bank, NOW.shift(-i), "-55.90", "NETFLIX.COM")
    sign_up(api, "bia@example.com")
    bia_bank = account(api)
    assert suggestions(api) == {"recurring": [], "rules": []}
    for i in range(3):
        spend(api, bia_bank, NOW.shift(-i), "-39.90", "NETFLIX.COM")

    [mine] = suggestions(api)["recurring"]

    assert (mine["amount"], mine["count"]) == ("39.90", 3)


def test_one_suggestion_read_per_person_at_a_time(api: TestClient) -> None:
    from carteira.api.report_gate import (  # noqa: PLC0415
        ReportBusyError,
        get_finance_suggestions_gate,
    )

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    api.app.dependency_overrides[get_finance_suggestions_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/finance/suggestions", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_finance_suggestions_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429
