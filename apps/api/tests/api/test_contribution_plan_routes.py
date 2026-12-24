"""Aporte planejado e feito: soma da bolsa e da renda fixa, vigência e isolamento (banco real)."""

import uuid
from collections.abc import Iterator
from contextlib import AbstractContextManager
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.report_gate import ReportBusyError, ReportGate, get_contribution_plan_gate

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
        "15/03/2026;ITSA4;venda;50;12,00;0;BRL",
    ]
).encode()


def on_day(api: TestClient, day: date) -> None:
    api.app.dependency_overrides[today] = lambda: day  # type: ignore[attr-defined]


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    on_day(api, date(2026, 4, 2))
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def login(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def add_holding(api: TestClient, first: dict[str, str], *, reserve: bool = False) -> None:
    payload = {
        "name": "CDB Banco Exemplo",
        "asset_class": "renda_fixa",
        "currency": "BRL",
        "is_emergency_reserve": reserve,
        "first_entry": first,
    }
    created = api.post("/holdings", json=payload, headers=WEB)
    assert created.status_code == 201, created.text


def plan(api: TestClient, amount: str | None, currency: str = "BRL") -> int:
    body = {"currency": currency, "monthly_amount": amount}
    return api.put("/contribution-plan", json=body, headers=WEB).status_code


def months(api: TestClient, currency: str = "BRL") -> dict[str, dict[str, str | None]]:
    body = api.get("/contribution-plan", headers=WEB).json()
    return {m["month"]: m for item in body if item["currency"] == currency for m in item["months"]}


def test_done_adds_stocks_and_fixed_income_and_leaves_the_reserve_out(api: TestClient) -> None:
    login(api)
    assert api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB).is_success
    add_holding(api, {"entry_date": "2026-01-20", "kind": "deposit", "amount": "500.00"})
    add_holding(
        api, {"entry_date": "2026-01-21", "kind": "deposit", "amount": "9000.00"}, reserve=True
    )
    add_holding(api, {"entry_date": "2026-02-01", "kind": "balance", "amount": "7000.00"})

    found = months(api)

    assert next(iter(found)) == "2025-05"
    assert list(found)[-1] == "2026-04"
    assert len(found) == 12
    assert found["2026-01"] == {
        "month": "2026-01",
        "planned": None,
        "done": "1500.00",
        "stocks": "1000.00",
        "holdings": "500.00",
    }
    assert found["2026-02"]["done"] == "0.00"  # saldo de partida não é aporte
    assert found["2026-03"]["done"] == "-600.00"


def test_until_moves_the_window_to_a_closed_month_and_never_past_today(api: TestClient) -> None:
    login(api)
    assert api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB).is_success

    def window(until: str) -> list[dict[str, str]]:
        body = api.get("/contribution-plan", params={"until": until}, headers=WEB).json()
        return next(item["months"] for item in body if item["currency"] == "BRL")

    january = window("2026-01")
    assert (len(january), january[0]["month"], january[-1]["month"]) == (12, "2025-02", "2026-01")
    assert january[-1]["done"] == "1000.00"
    assert window("2030-01")[-1]["month"] == "2026-04"
    for bad in ("2026-13", "1900-01", "ontem"):
        response = api.get("/contribution-plan", params={"until": bad}, headers=WEB)
        assert response.status_code == 422


def test_the_plan_starts_this_month_and_keeps_past_months(api: TestClient) -> None:
    login(api)
    on_day(api, date(2026, 2, 10))
    assert plan(api, "800") == 204
    on_day(api, date(2026, 4, 2))
    assert plan(api, "1000.50") == 204
    assert plan(api, "1200") == 204  # no mesmo mês, troca

    found = months(api)

    assert [found[m]["planned"] for m in ("2026-01", "2026-02", "2026-03", "2026-04")] == [
        None,
        "800.00",
        "800.00",
        "1200.00",
    ]
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "contribution_plans"
    ]
    assert [(p["start_month"], p["monthly_amount"]) for p in exported] == [
        ("2026-02", "800.00"),
        ("2026-04", "1200.00"),
    ]

    assert plan(api, None) == 204
    assert [months(api)[m]["planned"] for m in ("2026-03", "2026-04")] == ["800.00", None]


def test_dollars_show_up_only_with_a_plan_or_a_move(api: TestClient) -> None:
    login(api)

    assert months(api, "USD") == {}
    assert plan(api, "100", "USD") == 204
    assert months(api, "USD")["2026-04"]["planned"] == "100.00"
    assert months(api)["2026-04"]["planned"] is None


@pytest.mark.parametrize(("per_user", "status"), [(True, 429), (False, 503)])
def test_a_busy_server_refuses_the_sum(api: TestClient, per_user: bool, status: int) -> None:
    class Busy(ReportGate):
        def slot(self, user_id: uuid.UUID) -> AbstractContextManager[None]:
            raise ReportBusyError(per_user=per_user)

    login(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    gate = Busy()
    overrides[get_contribution_plan_gate] = lambda: gate
    response = api.get("/contribution-plan", headers=WEB)
    overrides.pop(get_contribution_plan_gate)

    assert response.status_code == status


@pytest.mark.parametrize("bad", ["0", "-1", "1.234", "abc", "1000000000000"])
def test_bad_amounts_are_refused(api: TestClient, bad: str) -> None:
    login(api)

    assert plan(api, bad) == 422


def test_the_plan_is_per_portfolio_and_private(api: TestClient) -> None:
    login(api)
    plan(api, "900")
    ana = api.get("/portfolios", headers=WEB).json()[0]["id"]
    second = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB).json()["id"]
    other = {**WEB, "x-carteira-portfolio": second}
    body = api.get("/contribution-plan", headers=other).json()
    assert all(m["planned"] is None for m in body[0]["months"])

    login(api, "bia@example.com")
    assert months(api)["2026-04"]["planned"] is None
    stolen = {**WEB, "x-carteira-portfolio": ana}
    assert api.get("/contribution-plan", headers=stolen).status_code == 404
    change = {"currency": "BRL", "monthly_amount": "1"}
    assert api.put("/contribution-plan", json=change, headers=stolen).status_code == 404
    assert api.put("/contribution-plan", json=change).status_code == 403
    api.cookies.clear()
    assert api.get("/contribution-plan", headers=WEB).status_code == 401
