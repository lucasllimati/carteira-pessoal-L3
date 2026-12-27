"""Relatório do mês para a família (ADR 0047): permissão própria, só somas e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_share_finance_routes import (
    OWNER,
    PASSWORD,
    SECRET,
    STRANGER,
    VIEWER,
    WEB,
    december,
    finances,
    post,
    register,
    sign_in,
)

__all__ = ["december"]  # o "hoje" fixo daquele arquivo vale aqui também
pytestmark = pytest.mark.integration


def share(api: TestClient, **allow: bool) -> str:
    """A dona tem Finanças, uma compra, um provento e uma meta; dá o acesso e fica na sessão."""
    for email in (VIEWER, STRANGER, OWNER):
        register(api, email)
    finances(api)
    trade = {
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "10",
        "unit_price": "10.00",
        "trade_date": "2026-10-05",
        "fees": "0",
        "currency": "BRL",
    }
    post(api, "/trades", trade)
    income = {"ticker": "ITSA4", "pay_date": "2026-11-20", "kind": "dividendo", "amount": "7.50"}
    post(api, "/income", income)
    goal = {"target": "5000.00", "target_month": "2027-12"}
    assert api.put("/goals/net_worth", json=goal, headers=WEB).status_code == 204
    portfolio = api.get("/portfolios", headers=WEB).json()[0]["id"]
    body: dict[str, Any] = {"portfolio_id": portfolio, "email": VIEWER, "password": PASSWORD}
    return post(api, "/shares", body | allow)


def see(api: TestClient, share_id: str, month: str = "2026-11") -> Any:
    return api.get(f"/shared/{share_id}/report", params={"month": month}, headers=WEB)


def own(api: TestClient, month: str = "2026-11") -> Any:
    return api.get("/family/report", params={"month": month}, headers=WEB)


def test_the_month_without_finance_shows_only_investments(api: TestClient) -> None:
    share_id = share(api, allow_report=True)
    sign_in(api, VIEWER)

    response = see(api, share_id)

    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["owner_email"] == OWNER
    assert body["worth"] == {
        "month": "2026-11",
        "investments": "100.00",
        "stocks": "100.00",
        "holdings": "0.00",
        "accounts": None,
        "cards": None,
        "total": "100.00",
    }
    assert body["income"] == [{"currency": "BRL", "amount": "7.50"}]
    assert body["goals"] == [{"kind": "net_worth", "target": "5000.00", "target_month": "2027-12"}]
    assert body["finance"] is None
    for hidden in (SECRET, "Escondid", "inter", "ITSA4", "1400", "Saúde"):
        assert hidden not in response.text


def test_with_finance_it_matches_the_owners_own_report(api: TestClient) -> None:
    share_id = share(api, allow_report=True, allow_finance=True)
    mine = own(api).json()
    assert (mine["portfolio_name"], mine["owner_email"]) == (None, None)
    assert mine["worth"]["total"] == "1470.00"  # 100 aplicados + 1.400 em conta - 30 no cartão
    assert mine["previous"]["total"] == "1090.00"
    assert mine["finance"]["flows"][0]["expense"] == "80.00"
    sign_in(api, VIEWER)

    response = see(api, share_id)

    names = {"portfolio_name", "owner_email"}
    assert {k: v for k, v in response.json().items() if k not in names} == {
        k: v for k, v in mine.items() if k not in names
    }
    assert SECRET not in response.text


def test_it_is_off_by_default_and_404_without_the_permission(api: TestClient) -> None:
    share_id = share(api, allow_finance=True)
    assert api.get("/shares", headers=WEB).json()["given"][0]["allow_report"] is False
    sign_in(api, VIEWER)

    assert see(api, share_id).status_code == 404
    assert api.get(f"/shared/{share_id}", headers=WEB).status_code == 200


def test_strangers_the_owner_and_revoked_access_get_404(api: TestClient) -> None:
    share_id = share(api, allow_report=True)
    assert see(api, share_id).status_code == 404
    sign_in(api, STRANGER)
    assert see(api, share_id).status_code == 404
    assert own(api).json()["worth"] is None  # o dela, vazio: nada da dona
    sign_in(api, OWNER)
    assert api.delete(f"/shares/{share_id}", headers=WEB).status_code == 204
    sign_in(api, VIEWER)
    assert see(api, share_id).status_code == 404


def test_each_visit_is_recorded_and_counts_for_the_daily_limit(
    api: TestClient, engine: Engine
) -> None:
    share_id = share(api, allow_report=True)
    sign_in(api, VIEWER)
    assert see(api, share_id).status_code == 200
    query = "SELECT detail FROM audit_events WHERE action = 'share.viewed'"
    with engine.connect() as connection:
        details = connection.execute(text(query)).scalars().all()
    assert len(details) == 1
    assert details[0].startswith("Relatório do mês visto por bi***@example.com")


def test_only_the_last_12_months_a_session_and_the_app(api: TestClient) -> None:
    share_id = share(api, allow_report=True)
    assert [own(api, m).status_code for m in ("2025-12", "2027-01", "2026-13")] == [422] * 3
    assert own(api, "2026-01").status_code == 200
    assert api.get("/family/report?month=2026-11").status_code == 403
    api.cookies.clear()
    assert own(api).status_code == 401
    assert see(api, share_id).status_code == 401


def test_the_history_only_has_months_that_can_be_opened(api: TestClient) -> None:
    share_id = share(api, allow_report=True, allow_finance=True)
    mine = own(api).json()["history"]
    assert [p["month"] for p in mine] == [f"2026-{m:02d}" for m in range(1, 12)]
    assert mine[0]["worth"] is None
    assert (mine[-1]["worth"], mine[-1]["income"], mine[-1]["spent"]) == (
        "1470.00",
        "7.50",
        "80.00",
    )
    assert mine[-2]["worth"] == own(api, "2026-10").json()["worth"]["total"]
    assert [p["month"] for p in own(api, "2026-01").json()["history"]] == ["2026-01"]

    sign_in(api, VIEWER)
    assert see(api, share_id).json()["history"] == mine


def test_without_the_finance_permission_the_history_has_no_money_flow(api: TestClient) -> None:
    share_id = share(api, allow_report=True)
    sign_in(api, VIEWER)
    last = see(api, share_id).json()["history"][-1]
    assert last == {
        "month": "2026-11",
        "worth": "100.00",
        "income": "7.50",
        "earned": None,
        "spent": None,
    }
