"""Orçamento por categoria (Finanças F3): padrão, exceção do mês, gasto e isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient) -> str:
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-10-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(api: TestClient, account_id: str, day: str, amount: str, category: str) -> None:
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": "Compra"}
    tx = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    api.patch(f"/finance/transactions/{tx}", json={"category_id": category}, headers=WEB)


def budget(api: TestClient, category: str, amount: str, month: str | None = None) -> int:
    body: dict[str, str | None] = {"amount": amount, "month": month}
    return api.put(f"/finance/budgets/{category}", json=body, headers=WEB).status_code


def month_view(api: TestClient, month: str) -> dict[str, object]:
    response = api.get("/finance/budgets", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_month_shows_budget_spent_remaining_and_status(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    spend(api, bank, "2026-11-05", "-450.00", names["Mercado"])
    spend(api, bank, "2026-11-06", "-120.00", names["Lazer"])

    assert budget(api, names["Mercado"], "500.00") == 204
    view = month_view(api, "2026-11")

    lines = {line["category_id"]: line for line in view["lines"]}  # type: ignore[union-attr]
    market = lines[names["Mercado"]]
    assert (market["budget"], market["spent"], market["remaining"], market["pct_used"]) == (
        "500.00",
        "450.00",
        "50.00",
        "90.0",
    )
    assert market["status"] == "warn"
    assert (lines[names["Lazer"]]["budget"], lines[names["Lazer"]]["status"]) == (None, "none")
    assert (view["total_budget"], view["total_spent"]) == ("500.00", "450.00")


def test_the_month_exception_replaces_the_default_only_that_month(api: TestClient) -> None:
    sign_up(api)
    account(api)
    gifts = categories(api)["Compras"]
    budget(api, gifts, "300.00")
    budget(api, gifts, "900.00", month="2026-12")

    nov = {line["category_id"]: line for line in month_view(api, "2026-11")["lines"]}  # type: ignore[union-attr]
    dec_view = month_view(api, "2026-12")
    dec = {line["category_id"]: line for line in dec_view["lines"]}  # type: ignore[union-attr]

    assert (nov[gifts]["budget"], dec[gifts]["budget"]) == ("300.00", "900.00")
    assert (nov[gifts]["month_only"], dec[gifts]["month_only"]) == (False, True)


def test_deleting_the_exception_brings_back_the_default(api: TestClient) -> None:
    sign_up(api)
    account(api)
    gifts = categories(api)["Compras"]
    budget(api, gifts, "300.00")
    budget(api, gifts, "900.00", month="2026-12")

    deleted = api.delete(f"/finance/budgets/{gifts}", params={"month": "2026-12"}, headers=WEB)

    assert deleted.status_code == 204
    dec = {line["category_id"]: line for line in month_view(api, "2026-12")["lines"]}  # type: ignore[union-attr]
    assert dec[gifts]["budget"] == "300.00"


def test_setting_again_replaces_and_does_not_duplicate(api: TestClient) -> None:
    sign_up(api)
    account(api)
    food = categories(api)["Alimentação"]

    budget(api, food, "100.00")
    budget(api, food, "150.00")

    lines = month_view(api, "2026-11")["lines"]
    assert [line["budget"] for line in lines] == ["150.00"]  # type: ignore[index, union-attr]


def test_income_categories_and_bad_amounts_are_refused(api: TestClient) -> None:
    sign_up(api)
    account(api)
    names = categories(api)

    assert budget(api, names["Salário"], "100.00") == 422
    assert budget(api, names["Mercado"], "0") == 422
    assert budget(api, names["Mercado"], "-5.00") == 422
    assert budget(api, names["Mercado"], "10.001") == 422
    assert budget(api, names["Mercado"], "10.00", month="2026-13") == 422


def test_deleting_the_category_deletes_its_budget(api: TestClient) -> None:
    sign_up(api)
    account(api)
    created = api.post(
        "/finance/categories", json={"kind": "expense", "name": "Academia"}, headers=WEB
    ).json()["id"]
    budget(api, created, "90.00")

    api.delete(f"/finance/categories/{created}", headers=WEB)

    assert month_view(api, "2026-11")["lines"] == []


def test_another_person_cannot_see_or_touch_my_budgets(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    account(api)
    ana_market = categories(api)["Mercado"]
    budget(api, ana_market, "500.00")
    sign_up(api, "bia@example.com")
    account(api)

    assert budget(api, ana_market, "1.00") == 404
    assert api.delete(f"/finance/budgets/{ana_market}", headers=WEB).status_code == 404
    assert month_view(api, "2026-11")["lines"] == []


def test_budgets_need_the_web_client_header(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/finance/budgets", params={"month": "2026-11"}).status_code == 403


def test_the_export_carries_the_budgets(api: TestClient) -> None:
    sign_up(api)
    account(api)
    gifts = categories(api)["Compras"]
    budget(api, gifts, "300.00")
    budget(api, gifts, "900.00", month="2026-12")

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 55
    budgets = {(b["category_id"], b["month"]): b["amount"] for b in body["finance"]["budgets"]}
    assert budgets == {(gifts, None): "300.00", (gifts, "2026-12"): "900.00"}


def test_a_month_out_of_range_is_a_validation_error(api: TestClient) -> None:
    sign_up(api)
    account(api)
    food = categories(api)["Alimentação"]

    assert api.get("/finance/budgets", params={"month": "9999-12"}, headers=WEB).status_code == 422
    assert api.get("/finance/summary", params={"month": "9999-12"}, headers=WEB).status_code == 422
    assert budget(api, food, "10.00", month="1900-01") == 422
