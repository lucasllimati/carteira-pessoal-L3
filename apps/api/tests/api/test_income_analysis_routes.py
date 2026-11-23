"""`GET /income/analysis`: proventos filtrados por período, tipo, classe e ativo (banco real)."""

from collections.abc import Iterator
from datetime import date

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
INCOME = [
    {"pay_date": "2026-01-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "10.00"},
    {"pay_date": "2026-01-14", "ticker": "HGLG11", "kind": "rendimento", "amount": "30.00"},
    {"pay_date": "2026-02-13", "ticker": "HGLG11", "kind": "rendimento", "amount": "30.00"},
    {"pay_date": "2026-03-16", "ticker": "ITSA4", "kind": "jcp", "amount": "20.00"},
]


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 3, 31)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up_with_income(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    for item in INCOME:
        assert api.post("/income", json=item, headers=WEB).status_code == 201


def test_default_period_is_the_last_twelve_months(api: TestClient) -> None:
    sign_up_with_income(api)

    body = api.get("/income/analysis", headers=WEB).json()

    assert (body["start"], body["end"], body["months_count"]) == ("2025-04", "2026-03", 12)
    assert body["totals"] == [{"currency": "BRL", "total": "90.00", "monthly_average": "7.50"}]


def test_filters_change_totals_groups_and_series(api: TestClient) -> None:
    sign_up_with_income(api)

    body = api.get(
        "/income/analysis",
        params={"start": "2026-01", "end": "2026-03", "asset_class": "fiis"},
        headers=WEB,
    ).json()

    assert body["totals"] == [{"currency": "BRL", "total": "60.00", "monthly_average": "20.00"}]
    assert [(m["month"], m["amount"]) for m in body["by_month"]] == [
        ("2026-01", "30.00"),
        ("2026-02", "30.00"),
        ("2026-03", "0.00"),
    ]
    assert [g["key"] for g in body["by_ticker"]] == ["HGLG11"]
    assert body["by_class"][0] | {"share_pct": body["by_class"][0]["share_pct"]} == {
        "key": "fiis",
        "currency": "BRL",
        "total": "60.00",
        "monthly_average": "20.00",
        "share_pct": "100.00",
        "months_paid": 2,
    }
    assert body["available_tickers"] == ["HGLG11", "ITSA4"]


def test_several_values_of_one_filter(api: TestClient) -> None:
    sign_up_with_income(api)

    body = api.get(
        "/income/analysis?start=2026-01&end=2026-03&kind=dividendo&kind=jcp", headers=WEB
    ).json()

    assert body["totals"][0]["total"] == "30.00"


@pytest.mark.parametrize(
    "params",
    [{"start": "2026-13"}, {"start": "2026-05", "end": "2026-01"}, {"start": "1990-01"}],
)
def test_invalid_periods_are_422(api: TestClient, params: dict[str, str]) -> None:
    sign_up_with_income(api)

    assert api.get("/income/analysis", params=params, headers=WEB).status_code == 422


def test_analysis_belongs_to_its_owner(api: TestClient) -> None:
    sign_up_with_income(api, "ana@example.com")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    body = api.get("/income/analysis", headers=WEB).json()

    assert body["totals"] == []
    assert body["available_tickers"] == []


def test_analysis_needs_login(api: TestClient) -> None:
    api.cookies.clear()

    assert api.get("/income/analysis", headers=WEB).status_code == 401
