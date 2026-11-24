"""`GET /market/close`: fechamento público de um ativo numa data (sugestão do preço no
lançamento manual). Só existe com a busca no provedor (opt-in das cotações ou um
clique): sem isso, o cache global nunca é lido, então ninguém descobre o que outra
pessoa da instalação consultou."""

from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.close_limit import CloseLookupLimiter, get_close_limiter
from carteira.api.deps import today
from carteira.api.routes.portfolio import get_history_provider
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
# Pregões de ITSA4 na virada de 2023 para 2024 (1º de janeiro é feriado).
CLOSES = {
    "ITSA4": {
        date(2023, 12, 27): Decimal("10.10"),
        date(2023, 12, 28): Decimal("10.47999954"),
        date(2024, 1, 2): Decimal("10.50"),
        date(2024, 1, 3): Decimal("10.60"),
        date(2024, 1, 9): Decimal("10.90"),
    },
    "PENNY": {date(2024, 1, 2): Decimal("0.01234567")},
}


class FakeHistory:
    def __init__(self) -> None:
        self.asked: list[str] = []
        self.failing = False

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.extend(requests)
        if self.failing:
            return dict.fromkeys(requests)
        return {
            ticker: {d: c for d, c in CLOSES.get(ticker, {}).items() if low <= d <= high}
            for ticker, (_, low, high) in requests.items()
        }


@pytest.fixture
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake = FakeHistory()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2024, 1, 10)
    overrides[get_history_provider] = lambda: fake
    limiter = CloseLookupLimiter()
    overrides[get_close_limiter] = lambda: limiter
    yield fake
    for dependency in (today, get_history_provider, get_close_limiter):
        overrides.pop(dependency, None)


def log_in(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def close(api: TestClient, **params: str) -> dict[str, object]:
    query = {"ticker": "ITSA4", "date": "2024-01-02"} | params
    response = api.get("/market/close", params=query, headers=WEB)
    return {"status": response.status_code, **response.json()}


def test_close_of_a_trading_day(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    body = close(api)

    assert body == {
        "status": 200,
        "ticker": "ITSA4",
        "currency": "BRL",
        "date": "2024-01-02",
        "close": "10.50",
        "close_date": "2024-01-02",
    }


def test_a_holiday_uses_the_last_trading_day_before_rounded_to_cents(
    api: TestClient, history: FakeHistory
) -> None:
    """O provedor manda 10,47999954: o preço sugerido é 10,48 (HALF_EVEN), como no pregão."""
    log_in(api)

    body = close(api, date="2024-01-01")

    assert (body["close"], body["close_date"]) == ("10.48", "2023-12-28")


def test_prices_below_one_keep_four_decimals(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    assert close(api, ticker="PENNY")["close"] == "0.0123"


def test_today_has_not_closed_yet_so_yesterday_is_used(
    api: TestClient, history: FakeHistory
) -> None:
    log_in(api)

    body = close(api, date="2024-01-10")

    assert (body["close"], body["close_date"]) == ("10.90", "2024-01-09")


def test_a_failing_provider_never_serves_the_cache(api: TestClient, history: FakeHistory) -> None:
    """A série que uma pessoa deixou no cache não aparece para outra quando o provedor
    falha justo no pedaço que falta."""
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2024, 1, 3)
    log_in(api, "ana@example.com")
    assert close(api)["close"] == "10.50"  # cache de ITSA4 até 02/01
    overrides[today] = lambda: date(2024, 1, 10)
    history.failing = True
    log_in(api, "bia@example.com")

    body = close(api, date="2024-01-09")

    assert (body["status"], body["close"]) == (200, None)


def test_an_empty_answer_is_asked_again_next_time(api: TestClient, history: FakeHistory) -> None:
    """Um ticker sem dados (ou um vazio passageiro do provedor) não vira cache negativo."""
    log_in(api)

    first = close(api, ticker="XPTO3")
    second = close(api, ticker="XPTO3")

    assert (first["close"], second["close"]) == (None, None)
    assert history.asked.count("XPTO3") == 2


@pytest.mark.parametrize(
    "params",
    [
        {"date": "2024-02-01"},
        {"date": "1999-12-31"},
        {"ticker": "ITSA4;DROP"},
        {"ticker": ""},
        {"currency": "EUR"},
    ],
)
def test_invalid_requests_are_422(
    api: TestClient, history: FakeHistory, params: dict[str, str]
) -> None:
    log_in(api)

    assert close(api, **params)["status"] == 422
    assert history.asked == []


def test_the_lookup_needs_the_web_client(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    response = api.get("/market/close", params={"ticker": "ITSA4", "date": "2024-01-02"})

    assert response.status_code == 403
    assert history.asked == []


def test_lookups_are_limited_per_person(api: TestClient, history: FakeHistory) -> None:
    log_in(api)

    statuses = [close(api, ticker=f"AAAA{n}")["status"] for n in range(21)]

    assert statuses[:20] == [200] * 20
    assert statuses[20] == 429


def test_close_needs_login(api: TestClient, history: FakeHistory) -> None:
    api.cookies.clear()

    assert close(api)["status"] == 401
