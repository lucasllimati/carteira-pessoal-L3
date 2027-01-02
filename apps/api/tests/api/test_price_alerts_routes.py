"""Gráfico com indicadores e alertas de preço (banco real, provedores falsos)."""

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_price_ranges_routes import TODAY, FakeHistory, login_with_portfolio, watch

from carteira.api.deps import today
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
CHART = "/portfolio/price-chart"
ALERTS = "/portfolio/price-alerts"


class FakeQuotes:
    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        return {
            t: Quote(t, Money(Decimal(11), currency), datetime.now(UTC), None)
            for t, currency in tickers.items()
        }


@pytest.fixture(autouse=True)
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake = FakeHistory()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = lambda: fake
    overrides[get_quote_provider] = FakeQuotes
    yield fake
    for dependency in (today, get_history_provider, get_quote_provider):
        overrides.pop(dependency, None)


def add(api: TestClient, **changes: str) -> int:
    body = {"ticker": "ITSA4", "currency": "BRL", "direction": "up", "price": "10.50"}
    return api.post(ALERTS, json={**body, **changes}, headers=WEB).status_code


def alerts(api: TestClient, query: str = "?quotes=true") -> list[dict[str, Any]]:
    return api.get(f"{ALERTS}{query}", headers=WEB).json()  # type: ignore[no-any-return]


def test_the_chart_has_indicators_and_my_trades(api: TestClient) -> None:
    login_with_portfolio(api)

    found = api.get(f"{CHART}?ticker=itsa4&days=180&quotes=true", headers=WEB).json()

    last = found["points"][-1]
    assert last["date"] == str(TODAY - timedelta(days=1))
    assert Decimal(last["close"]) == 11
    assert (last["average_20"], last["average_200"]) == ("11.00", "11.00")
    assert (last["lower"], last["upper"], last["rsi"]) == ("11.00", "11.00", None)
    [trade] = found["trades"]
    assert (trade["date"], trade["side"], Decimal(trade["price"])) == ("2026-01-10", "buy", 10)


def test_without_quotes_nothing_is_asked(api: TestClient, history: FakeHistory) -> None:
    login_with_portfolio(api)
    found = api.get(f"{CHART}?ticker=ITSA4", headers=WEB).json()
    assert (found["points"], found["trades"], history.asked) == ([], [], [])


def test_only_held_watched_or_alerted_assets(api: TestClient, history: FakeHistory) -> None:
    login_with_portfolio(api)
    url = f"{CHART}?ticker=TAEE11&quotes=true"
    assert api.get(url, headers=WEB).status_code == 404
    assert history.asked == []
    watch(api, "TAEE11")
    assert api.get(url, headers=WEB).status_code == 200
    assert add(api, ticker="VALE3") == 204
    assert api.get(f"{CHART}?ticker=VALE3&quotes=true", headers=WEB).status_code == 200


def test_alerts_say_which_arrived_only_with_quotes(api: TestClient) -> None:
    login_with_portfolio(api)
    assert add(api) == 204
    assert add(api, direction="down", price="9") == 204

    assert [(a["direction"], a["reached_on"]) for a in alerts(api)] == [
        ("up", str(TODAY)),
        ("down", None),
    ]
    assert {(a["price_now"], a["reached_on"]) for a in alerts(api, "")} == {(None, None)}


def test_the_same_alert_twice_and_odd_values_are_refused(api: TestClient) -> None:
    login_with_portfolio(api)
    assert add(api) == 204
    assert add(api, price="10.5000") == 422
    for changes in ({"price": "0"}, {"ticker": "@@"}, {"direction": "left"}, {"currency": "EUR"}):
        assert add(api, **changes) == 422
    exported = api.post(
        "/account/export", json={"password": "cavalo bateria grampo correto"}, headers=WEB
    ).json()
    assert [row["ticker"] for row in exported["price_alerts"]] == ["ITSA4"]


def test_alerts_are_private(api: TestClient) -> None:
    login_with_portfolio(api)
    assert add(api) == 204
    key = alerts(api)[0]["id"]

    login_with_portfolio(api, "bia@example.com")
    assert alerts(api) == []
    assert api.delete(f"{ALERTS}/{key}", headers=WEB).status_code == 404
    assert add(api) == 204
    assert api.delete(f"{ALERTS}/{alerts(api)[0]['id']}", headers=WEB).status_code == 204
    assert alerts(api) == []


@pytest.mark.parametrize("path", [f"{CHART}?ticker=ITSA4", ALERTS])
def test_login_and_the_web_header_are_required(api: TestClient, path: str) -> None:
    api.cookies.clear()
    assert api.get(path, headers=WEB).status_code == 401
    login_with_portfolio(api)
    assert api.get(path).status_code == 403


def test_the_dollar_is_for_everyone_and_can_have_an_alert(
    api: TestClient, history: FakeHistory
) -> None:
    login_with_portfolio(api)
    url = f"{CHART}?ticker=BRL%3DX&quotes=true"

    assert api.get(url, headers=WEB).json()["points"]
    assert api.get(f"{url}&currency=USD", headers=WEB).status_code == 404
    assert add(api, ticker="BRL=X", price="6.00") == 204
    assert add(api, ticker="EURBRL=X") == 422
    assert [a["ticker"] for a in alerts(api)] == ["BRL=X"]
