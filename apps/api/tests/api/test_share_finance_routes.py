"""Totais de Finanças para a família (ADR 0026): permissão própria e só somas."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
OWNER, VIEWER, STRANGER = "ana@example.com", "bia@example.com", "caio@example.com"
SECRET = "FARMACIA SEGREDO"


@pytest.fixture(autouse=True)
def december(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 12, 15)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def register(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201, response.text


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200


def post(api: TestClient, path: str, body: dict[str, Any]) -> str:
    response = api.post(path, json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def finances(api: TestClient) -> None:
    """Conta com 1.000 e um cartão; em novembro recebe 500, gasta 80 (30 no cartão) e paga
    40 por terceiros; em outubro gasta 10."""
    bank = post(
        api,
        "/finance/accounts",
        {
            "name": "Conta Escondida",
            "institution": "inter",
            "opening_balance": "1000.00",
            "opening_date": "2026-10-01",
        },
    )
    card = post(
        api,
        "/finance/accounts",
        {
            "name": "Cartão Escondido",
            "institution": "inter",
            "kind": "credit_card",
            "closing_day": 25,
            "due_day": 5,
            "opening_balance": "0.00",
            "opening_date": "2026-10-01",
        },
    )
    names = {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}
    rows = [
        (bank, "2026-11-05", "500.00", None),
        (bank, "2026-11-06", "-50.00", "Saúde"),
        (card, "2026-11-07", "-30.00", None),
        (bank, "2026-11-08", "-40.00", "Para terceiros (a receber)"),
        (bank, "2026-10-08", "-10.00", "Saúde"),
    ]
    for account, day, amount, category in rows:
        body = {"account_id": account, "posted_on": day, "amount": amount, "description": SECRET}
        created = post(api, "/finance/transactions", body)
        if category is not None:
            changed = api.patch(
                f"/finance/transactions/{created}",
                json={"category_id": names[category]},
                headers=WEB,
            )
            assert changed.status_code == 204, changed.text


def share(api: TestClient, *, allow_finance: bool) -> str:
    """As três contas; a dona tem Finanças, dá o acesso e fica na sessão."""
    for email in (VIEWER, STRANGER, OWNER):
        register(api, email)
    finances(api)
    portfolio = api.get("/portfolios", headers=WEB).json()[0]["id"]
    body: dict[str, Any] = {"portfolio_id": portfolio, "email": VIEWER, "password": PASSWORD}
    return post(api, "/shares", body | ({"allow_finance": True} if allow_finance else {}))


def see(api: TestClient, share_id: str, month: str = "2026-11") -> Any:
    return api.get(f"/shared/{share_id}/finance", params={"month": month}, headers=WEB)


def test_viewer_sees_only_the_totals(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    sign_in(api, VIEWER)

    response = see(api, share_id)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert set(body) == {"month", "balances", "flows", "categories"}
    assert body["balances"] == [{"currency": "BRL", "cash": "1400.00", "cards": "-30.00"}]
    assert body["flows"] == [
        {"month": "2026-11", "currency": "BRL", "income": "500.00", "expense": "80.00"}
    ]
    assert body["categories"] == [
        {"name": "Saúde", "kind": "expense", "currency": "BRL", "total": "50.00"},
        {"name": None, "kind": "expense", "currency": "BRL", "total": "30.00"},
        {"name": None, "kind": "income", "currency": "BRL", "total": "500.00"},
    ]
    for hidden in (SECRET, "Escondid", "inter", "terceiros"):
        assert hidden not in response.text


def test_a_card_credit_without_category_is_not_income_for_the_viewer(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    accounts = {a["name"]: a["id"] for a in api.get("/finance/accounts", headers=WEB).json()}
    credit = {
        "account_id": accounts["Cartão Escondido"],
        "posted_on": "2026-11-09",
        "amount": "25.00",
        "description": SECRET,
    }
    post(api, "/finance/transactions", credit)
    sign_in(api, VIEWER)

    body = see(api, share_id).json()

    assert body["balances"] == [{"currency": "BRL", "cash": "1400.00", "cards": "-5.00"}]
    assert (body["flows"][0]["income"], body["flows"][0]["expense"]) == ("500.00", "80.00")
    assert [c["total"] for c in body["categories"] if c["kind"] == "income"] == ["500.00"]


def test_totals_match_the_owners_own_summary(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    own = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()
    sign_in(api, VIEWER)

    assert see(api, share_id).json()["flows"] == own["trend"][-1:]


def test_without_the_permission_it_is_404_and_off_by_default(api: TestClient) -> None:
    share_id = share(api, allow_finance=False)
    assert api.get("/shares", headers=WEB).json()["given"][0]["allow_finance"] is False
    sign_in(api, VIEWER)

    assert see(api, share_id).status_code == 404
    assert api.get(f"/shared/{share_id}", headers=WEB).status_code == 200


def test_strangers_the_owner_and_revoked_access_get_404(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    assert see(api, share_id).status_code == 404  # a dona usa as próprias telas
    sign_in(api, STRANGER)
    assert see(api, share_id).status_code == 404

    sign_in(api, OWNER)
    assert api.delete(f"/shares/{share_id}", headers=WEB).status_code == 204
    sign_in(api, VIEWER)
    assert see(api, share_id).status_code == 404


def test_the_permission_does_not_open_the_finance_routes(api: TestClient) -> None:
    share(api, allow_finance=True)
    sign_in(api, VIEWER)

    assert api.get("/finance/accounts", headers=WEB).json() == []
    own = api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB)
    assert own.json() == []


def test_the_owner_sees_each_visit(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    sign_in(api, VIEWER)
    see(api, share_id)
    sign_in(api, OWNER)

    activity = api.get("/account/activity", headers=WEB).json()

    assert any("Totais de Finanças vistos por bi***@example.com" in str(item) for item in activity)
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["shares_given"][0]["allow_finance"] is True


def test_the_daily_limit_counts_every_screen(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("carteira.application.shares.MAX_VIEWS_PER_SHARE", 2)
    share_id = share(api, allow_finance=True)
    sign_in(api, VIEWER)

    assert api.get(f"/shared/{share_id}", headers=WEB).status_code == 200
    assert see(api, share_id).status_code == 200
    assert see(api, share_id).status_code == 429


def test_the_oldest_month_allowed_is_eleven_months_back(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    sign_in(api, VIEWER)

    assert see(api, share_id, "2026-01").status_code == 200


@pytest.mark.parametrize("month", ["2026-13", "0001-01", "x", "", "2025-12", "2027-01"])
def test_bad_months_are_refused(api: TestClient, month: str) -> None:
    share_id = share(api, allow_finance=True)
    sign_in(api, VIEWER)

    assert see(api, share_id, month).status_code == 422


def test_needs_login_and_the_web_header(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    sign_in(api, VIEWER)
    path = f"/shared/{share_id}/finance?month=2026-11"

    assert api.get(path).status_code == 403
    api.cookies.clear()
    assert api.get(path, headers=WEB).status_code == 401
