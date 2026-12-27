"""Gráficos de Finanças (etapa 6): para que serve o gasto, acumulado, próximas faturas, sobra e
remanejamento do orçamento, e isolamento. Dados sintéticos."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def on(api: TestClient, day: date) -> None:
    api.app.dependency_overrides[today] = lambda: day  # type: ignore[attr-defined]


@pytest.fixture(autouse=True)
def december(api: TestClient) -> Any:
    on(api, date(2026, 12, 20))
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    ok(api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB), 201)


def account(api: TestClient, **more: Any) -> str:
    body = {"name": "Conta", "institution": "inter", "opening_date": "2026-01-01"} | more
    return str(ok(api.post("/finance/accounts", json=body, headers=WEB), 201)["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in ok(api.get("/finance/categories", headers=WEB))}


def spend(api: TestClient, bank: str, day: str, amount: str, category: str | None) -> None:
    body = {"account_id": bank, "posted_on": day, "amount": amount, "category_id": category}
    ok(api.post("/finance/transactions", json=body | {"description": "Compra"}, headers=WEB), 201)


def budget(api: TestClient, category: str, status: int = 204, **body: Any) -> None:
    ok(api.put(f"/finance/budgets/{category}", json=body, headers=WEB), status)


def line(api: TestClient, category: str, month: str) -> dict[str, Any]:
    found = ok(api.get("/finance/budgets", params={"month": month}, headers=WEB))
    return next(item for item in found["lines"] if item["category_id"] == category)  # type: ignore[no-any-return]


def move(api: TestClient, source: str, target: str, amount: str, month: str = "2026-12") -> Any:
    body = {
        "month": month,
        "from_category_id": source,
        "to_category_id": target,
        "amount": amount,
    }
    return api.post("/finance/budgets/move", json=body, headers=WEB)


def test_what_the_spending_is_for(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    spend(api, bank, "2026-12-02", "-300.00", names["Mercado"])
    spend(api, bank, "2026-12-03", "20.00", names["Mercado"])  # estorno
    spend(api, bank, "2026-12-03", "-90.00", None)
    spend(api, bank, "2026-12-04", "-70.00", names["Para terceiros (a receber)"])
    body = {"category_id": names["Mercado"], "name": "Vinho", "nature": "lifestyle"}
    wine = ok(api.post("/finance/subcategories", json=body, headers=WEB), 201)["id"]
    entry = {
        "base": {
            "account_id": bank,
            "posted_on": "2026-12-05",
            "amount": "-100.00",
            "description": "Compra",
        },
        "category_id": names["Mercado"],
        "parts": [{"category_id": names["Mercado"], "subcategory_id": wine, "amount": "40.00"}],
    }
    response = api.post("/finance/entries", json=entry, headers=WEB)
    assert response.status_code in {200, 201}, response.text

    found = ok(api.get("/finance/insights", params={"month": "2026-12"}, headers=WEB))
    assert found["natures"] == [
        {"nature": "essential", "total": "340.00"},
        {"nature": None, "total": "90.00"},
        {"nature": "lifestyle", "total": "40.00"},
    ]
    assert found["subcategories"] == [
        {"category_id": names["Mercado"], "subcategory_id": wine, "total": "40.00"}
    ]


def test_the_month_so_far_against_the_usual(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    spend(api, bank, "2026-10-01", "-100.00", names["Lazer"])
    spend(api, bank, "2026-11-10", "-200.00", names["Lazer"])
    spend(api, bank, "2026-12-01", "-30.00", names["Lazer"])

    pace = ok(api.get("/finance/insights", params={"month": "2026-12"}, headers=WEB))["pace"]
    assert (pace["months"], len(pace["days"])) == (2, 31)
    assert pace["days"][0] == {"day": "2026-12-01", "spent": "30.00", "normal": "50.00"}
    assert pace["days"][19]["normal"] == "150.00"
    assert (pace["days"][19]["spent"], pace["days"][20]["spent"]) == ("30.00", None)


def test_the_leftover_goes_to_the_next_month(api: TestClient) -> None:
    on(api, date(2026, 10, 5))
    sign_up(api)
    bank, names = account(api), categories(api)
    market = names["Mercado"]
    budget(api, market, amount="500.00", month="2026-10", carry=True, status=422)
    budget(api, market, amount="500.00", carry=True)
    spend(api, bank, "2026-09-05", "-10.00", market)  # antes de ligar: não conta
    spend(api, bank, "2026-10-05", "-450.00", market)
    assert line(api, market, "2026-10")["carried"] == "0.00"
    # Outubro ainda não fechou: nada passa.
    assert line(api, market, "2026-11")["carried"] == "0.00"

    on(api, date(2026, 11, 3))
    spend(api, bank, "2026-11-02", "-520.00", market)
    november = line(api, market, "2026-11")
    assert (november["budget"], november["carried"], november["remaining"]) == (
        "500.00",
        "50.00",
        "30.00",
    )
    assert (november["status"], november["carries"]) == ("warn", True)

    # O valor novo vale daqui para a frente: outubro continua com os 500 de antes.
    budget(api, market, amount="800.00")
    assert line(api, market, "2026-11")["carried"] == "50.00"
    assert line(api, market, "2026-10")["budget"] == "500.00"
    exported = ok(api.post("/account/export", json={"password": PASSWORD}, headers=WEB))
    kept = [b["carry_from"] for b in exported["finance"]["budgets"] if b["month"] is None]
    assert kept == ["2026-10"]

    budget(api, market, amount="800.00", carry=False)
    after = line(api, market, "2026-11")
    assert (after["carried"], after["carries"]) == ("0.00", False)


def test_moving_budget_only_in_the_month(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    fun, market = names["Lazer"], names["Mercado"]
    budget(api, fun, amount="300.00")
    budget(api, market, amount="500.00")
    spend(api, bank, "2026-12-02", "-100.00", fun)
    spend(api, bank, "2026-12-02", "-550.00", market)

    assert move(api, fun, market, "200.01").status_code == 409  # só 200 livres
    assert move(api, fun, fun, "10.00").status_code == 422
    assert move(api, names["Saúde"], market, "10.00").status_code == 409  # sem orçamento
    assert line(api, market, "2026-12")["budget"] == "500.00"

    assert move(api, fun, market, "50.00").status_code == 204
    assert line(api, fun, "2026-12")["budget"] == "250.00"
    moved = line(api, market, "2026-12")
    assert (moved["budget"], moved["status"], moved["month_only"]) == ("550.00", "warn", True)
    ok(api.get("/finance/budgets", params={"month": "2027-01"}, headers=WEB))
    assert move(api, fun, names["Saúde"], "20.00").status_code == 204  # sem orçamento, ganha um


def test_the_next_card_bills(api: TestClient) -> None:
    sign_up(api)
    card = account(api, name="Cartão", kind="credit_card", closing_day=5, due_day=12)
    for day, amount, text in (
        ("2026-12-01", "-100.00", "LOJA PARCELA 1/3"),
        ("2026-12-10", "-40.00", "PADARIA"),
        ("2026-12-11", "15.00", "ESTORNO PADARIA"),
    ):
        body = {"account_id": card, "posted_on": day, "amount": amount, "description": text}
        ok(api.post("/finance/transactions", json=body, headers=WEB), 201)

    url = f"/finance/cards/{card}/upcoming"
    found = ok(api.get(url, params={"month": "2026-12"}, headers=WEB))
    assert [(i["month"], i["purchases"], i["installments"], i["total"]) for i in found] == [
        ("2026-12", "100.00", "0.00", "100.00"),
        ("2027-01", "25.00", "100.00", "125.00"),
        ("2027-02", "0.00", "100.00", "100.00"),
        ("2027-03", "0.00", "0.00", "0.00"),
        ("2027-04", "0.00", "0.00", "0.00"),
        ("2027-05", "0.00", "0.00", "0.00"),
    ]
    assert found[0]["due"] == "2026-12-12"


def test_another_person_reaches_nothing(api: TestClient) -> None:
    sign_up(api)
    bank, names = account(api), categories(api)
    card = account(api, name="Cartão", kind="credit_card", closing_day=5, due_day=12)
    budget(api, names["Lazer"], amount="300.00", carry=True)
    spend(api, bank, "2026-12-02", "-100.00", names["Lazer"])

    sign_up(api, "bia@example.com")
    mine = categories(api)
    budget(api, mine["Lazer"], amount="300.00")
    found = ok(api.get("/finance/insights", params={"month": "2026-12"}, headers=WEB))
    assert (found["natures"], found["subcategories"]) == ([], [])
    assert all(d["spent"] in {None, "0.00"} for d in found["pace"]["days"])
    url = f"/finance/cards/{card}/upcoming?month=2026-12"
    assert api.get(url, headers=WEB).status_code == 404
    assert move(api, mine["Lazer"], names["Lazer"], "10.00").status_code == 404
    assert move(api, names["Lazer"], mine["Lazer"], "10.00").status_code == 404
    assert line(api, mine["Lazer"], "2026-12")["budget"] == "300.00"


def test_a_session_and_the_app_are_required(api: TestClient) -> None:
    sign_up(api)
    assert api.post("/finance/budgets/move", json={}).status_code == 403
    api.cookies.clear()
    for url in ("/finance/insights?month=2026-12", "/finance/cards/x/upcoming?month=2026-12"):
        assert api.get(url, headers=WEB).status_code == 401
