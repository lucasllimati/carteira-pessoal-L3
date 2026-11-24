"""`GET /market/close`: fechamento público de um ativo numa data (sugestão do preço no
lançamento manual). Cache global; o provedor só é chamado com `fetch=true`."""

from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.routes.portfolio import get_history_provider
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
# Pregões de ITSA4 na virada de 2023 para 2024 (1º de janeiro é feriado).
CLOSES = {
    date(2023, 12, 27): Decimal("10.10"),
    date(2023, 12, 28): Decimal("10.20"),
    date(2024, 1, 2): Decimal("10.50"),
    date(2024, 1, 3): Decimal("10.60"),
}


class FakeHistory:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.extend(requests)
        return {
            ticker: (
                {d: c for d, c in CLOSES.items() if low <= d <= high} if ticker == "ITSA4" else {}
            )
            for ticker, (_, low, high) in requests.items()
        }


@pytest.fixture
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake = FakeHistory()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2024, 1, 10)
    overrides[get_history_provider] = lambda: fake
    yield fake
    for dependency in (today, get_history_provider):
        overrides.pop(dependency, None)


def log_in(api: TestClient) -> None:
    api.cookies.clear()
    response = api.post(
        "/auth/register", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert response.status_code == 201


def close(api: TestClient, **params: str) -> dict[str, object]:
    query = {"ticker": "ITSA4", "date": "2024-01-02"} | params
    response = api.get("/market/close", params=query, headers=WEB)
    return {"status": response.status_code, **response.json()}


def test_close_of_a_trading_day(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    body = close(api, fetch="true")

    assert body == {
        "status": 200,
        "ticker": "ITSA4",
        "currency": "BRL",
        "date": "2024-01-02",
        "close": "10.50",
        "close_date": "2024-01-02",
    }


def test_a_holiday_uses_the_last_trading_day_before(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    body = close(api, date="2024-01-01", fetch="true")

    assert (body["close"], body["close_date"]) == ("10.20", "2023-12-28")


def test_without_fetch_only_the_cache_is_used(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    empty = close(api)
    close(api, fetch="true")
    cached = close(api, date="2024-01-03")

    assert (empty["status"], empty["close"]) == (200, None)
    assert history.asked == ["ITSA4"]  # só o pedido com fetch=true foi ao provedor
    assert cached["close"] == "10.60"


def test_a_ticker_with_no_close_answers_null(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    body = close(api, ticker="XPTO3", fetch="true")

    assert (body["status"], body["close"], body["close_date"]) == (200, None, None)


@pytest.mark.parametrize(
    "params",
    [{"date": "2024-02-01"}, {"ticker": "ITSA4;DROP"}, {"ticker": ""}, {"currency": "EUR"}],
)
def test_invalid_requests_are_422(
    api: TestClient, history: FakeHistory, params: dict[str, str]
) -> None:
    log_in(api)

    assert close(api, **params)["status"] == 422


def test_fetching_needs_the_web_client(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    response = api.get(
        "/market/close", params={"ticker": "ITSA4", "date": "2024-01-02", "fetch": "true"}
    )

    assert response.status_code == 403
    assert history.asked == []


def test_close_needs_login(api: TestClient, history: FakeHistory) -> None:
    api.cookies.clear()

    assert close(api)["status"] == 401
