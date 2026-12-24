"""Categoria fora dos totais (dinheiro para investimentos): resumo, calendário, saldo,
exportação e isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def setup(api: TestClient) -> tuple[str, dict[str, str]]:
    body = {"name": "Conta", "institution": "inter", "opening_date": "2026-11-01"}
    bank = api.post("/finance/accounts", json=body, headers=WEB).json()["id"]
    names = {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}
    new = {"kind": "expense", "name": "Investimentos"}
    names["Investimentos"] = api.post("/finance/categories", json=new, headers=WEB).json()["id"]
    return str(bank), names


def add(api: TestClient, bank: str, amount: str, category: str) -> None:
    body = {"account_id": bank, "posted_on": "2026-11-05", "amount": amount, "description": "X"}
    tx = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    api.patch(f"/finance/transactions/{tx}", json={"category_id": category}, headers=WEB)


def mark(api: TestClient, category: str, neutral: bool) -> int:
    url = f"/finance/categories/{category}/neutral"
    return api.put(url, json={"neutral": neutral}, headers=WEB).status_code


def test_a_neutral_category_leaves_the_totals_but_not_the_balance(api: TestClient) -> None:
    sign_up(api)
    bank, names = setup(api)
    add(api, bank, "-900.00", names["Investimentos"])
    add(api, bank, "-100.00", names["Mercado"])

    assert mark(api, names["Investimentos"], True) == 204

    params = {"month": "2026-11"}
    summary = api.get("/finance/summary", params=params, headers=WEB).json()
    assert [(t["category_id"], t["total"]) for t in summary["totals"]] == [
        (names["Mercado"], "100.00")
    ]
    flow = next(f for f in summary["trend"] if f["month"] == "2026-11")
    assert flow["expense"] == "100.00"
    assert summary["accounts"][0]["balance"] == "-1000.00"
    days = api.get("/finance/days", params=params, headers=WEB).json()
    assert [d["expense"] for d in days] == ["100.00"]
    history = api.get("/finance/spending-history", params=params, headers=WEB).json()
    assert [r["category_id"] for r in history["rows"]] == [names["Mercado"]]
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert export["version"] == 46
    assert [c["name"] for c in export["finance"]["categories"] if c["neutral"]] == ["Investimentos"]


def test_turning_it_off_brings_the_spending_back_and_fallbacks_always_count(
    api: TestClient,
) -> None:
    sign_up(api)
    bank, names = setup(api)
    add(api, bank, "-900.00", names["Investimentos"])
    mark(api, names["Investimentos"], True)

    assert mark(api, names["Investimentos"], False) == 204
    assert mark(api, names["Outros"], True) == 409

    summary = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()
    assert [t["total"] for t in summary["totals"]] == ["900.00"]


def test_another_persons_category_is_not_found(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    _, names = setup(api)
    sign_up(api, "bia@example.com")
    setup(api)

    assert mark(api, names["Mercado"], True) == 404


def test_the_projected_balance_still_counts_the_money_that_left(api: TestClient) -> None:
    from datetime import date  # noqa: PLC0415

    from carteira.api.deps import today  # noqa: PLC0415

    sign_up(api)
    bank, names = setup(api)
    body = {"account_id": bank, "posted_on": "2026-11-10", "amount": "-500.00", "description": "X"}
    tx = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    api.patch(
        f"/finance/transactions/{tx}", json={"category_id": names["Investimentos"]}, headers=WEB
    )
    budget = {"amount": "300.00", "month": None}
    api.put(f"/finance/budgets/{names['Investimentos']}", json=budget, headers=WEB)
    mark(api, names["Investimentos"], True)
    api.app.dependency_overrides[today] = lambda: date(2026, 12, 2)  # type: ignore[attr-defined]
    try:
        params = {"month": "2026-12"}
        view = api.get("/finance/forecast", params=params, headers=WEB).json()
        budgets = api.get("/finance/budgets", params=params, headers=WEB).json()
    finally:
        api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]

    assert view["balance"]["expense"] == "500.00"
    assert view["months"][0]["budget"] == "0.00"
    assert budgets["total_budget"] == "0.00"


def test_the_receivable_category_always_counts(api: TestClient) -> None:
    sign_up(api)
    _, names = setup(api)

    assert mark(api, names["Para terceiros (a receber)"], True) == 409
