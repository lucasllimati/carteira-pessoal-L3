"""Previdência na API: cadastro, aportes do ano, limite do PGBL, isolamento e exportação."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration
WEB = {"X-Carteira-Client": "web"}
PASSWORD = "cavalo bateria grampo correto"
PGBL: dict[str, Any] = {
    "name": "PGBL Exemplo",
    "asset_class": "fundos",
    "pension_plan": "pgbl",
    "pension_regime": "regressive",
}


@pytest.fixture(autouse=True)
def december(api: TestClient) -> Iterator[None]:
    app = api.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[today] = lambda: date(2026, 12, 15)
    yield
    app.dependency_overrides.pop(today, None)


def sign_up(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD, "accept_terms": True}
    response = api.post("/auth/register", json=body, headers=WEB)
    assert response.status_code == 201, response.text


def create(api: TestClient, **extra: Any) -> str:
    response = api.post("/holdings", json=PGBL | extra, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def entry(api: TestClient, holding: str, day: str, amount: str, kind: str = "deposit") -> None:
    body = {"entry_date": day, "kind": kind, "amount": amount}
    response = api.post(f"/holdings/{holding}/entries", json=body, headers=WEB)
    assert response.status_code == 201, response.text


def pension(api: TestClient) -> Any:
    response = api.get("/pension", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()


def test_contributions_of_the_year_and_the_room_left(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    pgbl = create(api)
    entry(api, pgbl, "2025-03-10", "1000.00")
    entry(api, pgbl, "2026-03-10", "10000.00")
    entry(api, pgbl, "2026-12-01", "11500.00", "balance")  # saldo não é aporte
    vgbl = create(api, name="VGBL Exemplo", pension_plan="vgbl", pension_regime=None)
    entry(api, vgbl, "2026-04-10", "3000.00")

    body = pension(api)

    assert (body["year"], body["deduction_pct"], body["pgbl_year"]) == (2026, "12", "10000.00")
    assert body["last_day"] == "2026-12-30"
    plans = {p["name"]: p for p in body["plans"]}
    first = plans["PGBL Exemplo"]
    assert (first["contributed"], first["contributed_year"]) == ("11000.00", "10000.00")
    assert first["current_value"] == "11500.00"
    assert first["brackets"] == [{"pct": "35", "amount": "11000.00"}]
    assert first["next_drop"] == {"date": "2027-03-11", "pct": "30", "amount": "1000.00"}
    assert plans["VGBL Exemplo"]["regime"] is None

    room = api.post("/pension/deduction", json={"taxable_income": "100000.00"}, headers=WEB)
    assert room.headers["cache-control"] == "no-store"
    assert room.json() == {
        "limit": "12000.00",
        "contributed": "10000.00",
        "room": "2000.00",
        "excess": "0.00",
    }


def test_no_brackets_after_a_withdrawal_or_in_the_progressive_table(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    pgbl = create(api)
    entry(api, pgbl, "2025-03-10", "1000.00")
    entry(api, pgbl, "2026-03-10", "200.00", "withdrawal")
    other = create(api, name="Outro", pension_regime="progressive")
    entry(api, other, "2025-03-10", "1000.00")
    assert [p["brackets"] for p in pension(api)["plans"]] == [None, None]


def test_the_declaration_says_where_each_plan_goes(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    entry(api, create(api), "2025-03-10", "1000.00")
    vgbl = create(api, name="VGBL Exemplo", pension_plan="vgbl")
    entry(api, vgbl, "2025-03-10", "1000.00")
    pending = api.get("/tax/irpf?year=2025", headers=WEB).json()["pending"]
    found = {p["name"]: (p["code_hint"], p["reason"]) for p in pending}
    assert found["VGBL Exemplo"][0] == "99.06"
    assert "código 36" in found["PGBL Exemplo"][1]


@pytest.mark.parametrize(
    "extra",
    [
        {"asset_class": "renda_fixa"},
        {"currency": "USD"},
        {"pension_plan": None},
        {"pension_plan": "fapi"},
    ],
)
def test_incoherent_plan_is_refused(api: TestClient, extra: dict[str, Any]) -> None:
    sign_up(api, "ana@example.com")
    assert api.post("/holdings", json=PGBL | extra, headers=WEB).status_code == 422


def test_editing_export_and_other_people(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    pgbl = create(api)
    edited = PGBL | {"pension_regime": "progressive"}
    assert api.put(f"/holdings/{pgbl}", json=edited, headers=WEB).status_code == 204
    assert api.get("/holdings").json()[0]["pension_regime"] == "progressive"
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)
    assert '"pension_plan": "pgbl"' in exported.text or '"pension_plan":"pgbl"' in exported.text
    sign_up(api, "bruno@example.com")
    assert pension(api)["plans"] == []


def test_session_the_app_and_limits(api: TestClient) -> None:
    assert api.get("/pension", headers=WEB).status_code == 401
    assert api.get("/tax/year-dates", headers=WEB).status_code == 401
    sign_up(api, "ana@example.com")
    assert api.get("/pension").status_code == 403
    bad = [{"taxable_income": "-1"}, {"taxable_income": "1.001"}, {}, {"taxable_income": "NaN"}]
    for body in bad:
        assert api.post("/pension/deduction", json=body, headers=WEB).status_code == 422


def test_year_dates(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    body = api.get("/tax/year-dates", headers=WEB).json()
    assert body["statements_due"] == "2027-02-26"
    assert body["window"] is None
    assert body["previous"] == {"year": 2026, "start": "2026-03-23", "end": "2026-05-29"}
