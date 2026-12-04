"""`GET /market/ptax`: a PTAX de venda mais recente (provedor falso, sem rede)."""

from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_ptax_provider, today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


class FakePtax:
    def __init__(self) -> None:
        self.rates = {date(2026, 12, 2): Decimal("5.40"), date(2026, 12, 3): Decimal("5.4321")}
        self.asked: list[tuple[date, date]] = []

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        return self.rates


@pytest.fixture
def ptax(api: TestClient) -> Iterator[FakePtax]:
    fake = FakePtax()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_ptax_provider] = lambda: fake
    overrides[today] = lambda: date(2026, 12, 4)
    yield fake
    overrides.pop(get_ptax_provider, None)
    overrides.pop(today, None)


def sign_up(api: TestClient) -> None:
    body = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def test_answers_the_latest_published_rate(api: TestClient, ptax: FakePtax) -> None:
    sign_up(api)

    response = api.get("/market/ptax", headers=WEB)

    assert response.json() == {"rate": "5.4321", "date": "2026-12-03"}
    assert ptax.asked == [(date(2026, 11, 14), date(2026, 12, 4))]


def test_no_rate_is_empty_and_not_an_error(api: TestClient, ptax: FakePtax) -> None:
    sign_up(api)
    ptax.rates = {}

    assert api.get("/market/ptax", headers=WEB).json() == {"rate": None, "date": None}


def test_turned_off_nothing_is_asked(api: TestClient, ptax: FakePtax) -> None:
    sign_up(api)
    api.app.dependency_overrides[get_ptax_provider] = lambda: None  # type: ignore[attr-defined]

    assert api.get("/market/ptax", headers=WEB).json() == {"rate": None, "date": None}
    assert ptax.asked == []


def test_needs_a_login_and_the_web_client_header(api: TestClient, ptax: FakePtax) -> None:
    assert api.get("/market/ptax", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/market/ptax").status_code == 403
    assert ptax.asked == []


def test_a_rate_with_too_many_places_is_rounded(api: TestClient, ptax: FakePtax) -> None:
    sign_up(api)
    ptax.rates = {date(2026, 12, 3): Decimal("5.123456785")}

    assert api.get("/market/ptax", headers=WEB).json()["rate"] == "5.12345678"
