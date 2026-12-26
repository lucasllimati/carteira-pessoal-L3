"""`GET /portfolio/snapshot`: a carteira numa data passada ao lado da de hoje."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.report_gate import ReportBusyError, get_snapshot_gate
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 4, 2)


class FakeHistory:
    """Fechamento de 11 todo dia; nada para o XPTO3."""

    def __init__(self) -> None:
        self.asked: list[set[str]] = []

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(set(requests))
        return {
            ticker: None
            if ticker == "XPTO3"
            else {start + timedelta(days=i): Decimal(11) for i in range((end - start).days + 1)}
            for ticker, (_currency, start, end) in requests.items()
        }


class FakeQuotes:
    asked: ClassVar[list[set[str]]] = []

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        FakeQuotes.asked.append(set(tickers))
        if "ITSA4" not in tickers:
            return {}
        price = Money(Decimal(12), Currency.BRL)
        now = datetime(2026, 4, 2, 15, tzinfo=UTC)
        return {"ITSA4": Quote(ticker="ITSA4", price=price, day_change_pct=None, as_of=now)}


@pytest.fixture
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake = FakeHistory()
    FakeQuotes.asked.clear()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = lambda: fake
    overrides[get_quote_provider] = FakeQuotes
    yield fake
    for dependency in (today, get_history_provider, get_quote_provider):
        overrides.pop(dependency, None)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def trade(
    api: TestClient, day: str, ticker: str, quantity: str, *, side: str = "buy", money: str = "BRL"
) -> None:
    body = {
        "trade_date": day,
        "ticker": ticker,
        "side": side,
        "quantity": quantity,
        "unit_price": "10.00",
        "fees": "0",
        "currency": money,
    }
    assert api.post("/trades", json=body, headers=WEB).status_code == 201


def my_portfolio(api: TestClient) -> None:
    trade(api, "2025-11-10", "ITSA4", "100")
    trade(api, "2025-11-10", "MXRF11", "50")
    trade(api, "2025-11-10", "VOO", "1", money="USD")
    trade(api, "2026-02-10", "ITSA4", "20")
    trade(api, "2026-02-10", "XPTO3", "5")
    trade(api, "2026-03-10", "MXRF11", "50", side="sell")


def snapshot(api: TestClient, query: str) -> dict[str, object]:
    response = api.get(f"/portfolio/snapshot?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_quantity_and_value_of_each_asset_then_and_now(
    api: TestClient, history: FakeHistory
) -> None:
    sign_up(api)
    my_portfolio(api)

    data = snapshot(api, "day=2025-12-31&quotes=true")

    assert (data["day"], data["today"], data["currency"]) == ("2025-12-31", "2026-04-02", "BRL")
    none = {"quantity": "0", "value": "0.00", "at_cost": False}
    assert data["assets"] == [
        {
            "ticker": "ITSA4",
            "asset_class": "acoes",
            "custom_class": None,
            "then": {"quantity": "100", "value": "1100.00", "at_cost": False},
            "now": {"quantity": "120", "value": "1440.00", "at_cost": False},
        },
        {
            "ticker": "MXRF11",
            "asset_class": "fiis",
            "custom_class": None,
            "then": {"quantity": "50", "value": "550.00", "at_cost": False},
            "now": none,
        },
        {
            "ticker": "XPTO3",
            "asset_class": "acoes",
            "custom_class": None,
            "then": none,
            "now": {"quantity": "5", "value": "50.00", "at_cost": True},
        },
    ]


def test_dollars_are_a_picture_of_their_own(api: TestClient, history: FakeHistory) -> None:
    sign_up(api)
    my_portfolio(api)

    assets = snapshot(api, "day=2025-12-31&currency=USD&quotes=true")["assets"]

    assert [a["ticker"] for a in assets] == ["VOO"]  # type: ignore[attr-defined]


def test_without_quotes_nothing_is_asked_and_the_cost_counts(
    api: TestClient, history: FakeHistory
) -> None:
    sign_up(api)
    my_portfolio(api)
    snapshot(api, "day=2025-12-31&quotes=true")  # completa o cache global
    asked = (len(history.asked), len(FakeQuotes.asked))

    assets = snapshot(api, "day=2025-12-31")["assets"]

    assert assets[0]["then"] == {"quantity": "100", "value": "1000.00", "at_cost": True}  # type: ignore[index]
    assert assets[0]["now"] == {"quantity": "120", "value": "1200.00", "at_cost": True}  # type: ignore[index]
    assert (len(history.asked), len(FakeQuotes.asked)) == asked


def test_another_portfolio_of_mine_is_a_picture_of_its_own(
    api: TestClient, history: FakeHistory
) -> None:
    sign_up(api)
    my_portfolio(api)
    second = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]

    on_second = {**WEB, "x-carteira-portfolio": second}
    response = api.get("/portfolio/snapshot?day=2025-12-31&quotes=true", headers=on_second)

    assert (response.status_code, response.json()["assets"]) == (200, [])


@pytest.mark.parametrize("day", ["2026-04-02", "2027-01-01", "1899-12-31", "ontem"])
def test_only_a_past_day(api: TestClient, history: FakeHistory, day: str) -> None:
    sign_up(api)

    assert api.get(f"/portfolio/snapshot?day={day}", headers=WEB).status_code == 422


def test_another_person_never_sees_my_snapshot(api: TestClient, history: FakeHistory) -> None:
    sign_up(api)
    my_portfolio(api)
    ana = api.get("/portfolios", headers=WEB).json()[0]["id"]
    sign_up(api, "bia@example.com")

    assert snapshot(api, "day=2025-12-31&quotes=true")["assets"] == []
    someone_else = {**WEB, "x-carteira-portfolio": ana}
    response = api.get("/portfolio/snapshot?day=2025-12-31", headers=someone_else)
    assert response.status_code == 404


def test_it_needs_login_and_the_web_header(api: TestClient, history: FakeHistory) -> None:
    api.cookies.clear()
    assert api.get("/portfolio/snapshot?day=2025-12-31", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/portfolio/snapshot?day=2025-12-31").status_code == 403


def test_the_number_of_assets_has_a_cap(
    api: TestClient, history: FakeHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    my_portfolio(api)
    monkeypatch.setattr("carteira.application.value_history.MAX_SERIES_TICKERS", 1)

    assert api.get("/portfolio/snapshot?day=2025-12-31", headers=WEB).status_code == 422


@pytest.mark.parametrize(("per_user", "status"), [(True, 429), (False, 503)])
def test_one_snapshot_per_person_at_a_time(
    api: TestClient, history: FakeHistory, per_user: bool, status: int
) -> None:
    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=per_user)

    sign_up(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_snapshot_gate] = Busy
    try:
        response = api.get("/portfolio/snapshot?day=2025-12-31", headers=WEB)
    finally:
        overrides.pop(get_snapshot_gate, None)

    assert response.status_code == status
