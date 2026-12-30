"""`GET /market/side-by-side`: ativos de fora da carteira, com e sem proventos."""

from collections.abc import Iterator, Mapping
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.routes.market import get_public_history_provider
from carteira.api.routes.portfolio import get_history_provider
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
TODAY = date(2026, 4, 2)
RISE = date(2026, 2, 2)


class FakeHistory:
    """Tudo a 10, e VALE3 a 11 a partir de 2/2; o dólar parado em 5. NADA3 não existe."""

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        def price(ticker: str, day: date) -> Decimal:
            if ticker == "BRL=X":
                return Decimal(5)
            return Decimal(11) if ticker == "VALE3" and day >= RISE else Decimal(10)

        return {
            ticker: {}
            if ticker == "NADA3"
            else {
                start + timedelta(days=i): price(ticker, start + timedelta(days=i))
                for i in range((end - start).days + 1)
            }
            for ticker, (_, start, end) in requests.items()
        }


class FakePublic:
    """ITSA4 pagou 1 por ação em 2/3; FAIL3 não responde."""

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        return {code: None if code == "FAIL3" else [] for code in assets}

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        paid = {"ITSA4": [(date(2026, 3, 2), Decimal(1))]}
        return {code: paid.get(code, []) for code in requests}


@pytest.fixture
def market(api: TestClient) -> Iterator[None]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    fakes = {
        today: lambda: TODAY,
        get_history_provider: FakeHistory,
        get_public_history_provider: FakePublic,
    }
    before = {key: overrides.get(key) for key in fakes}
    overrides.update(fakes)
    yield
    for key, value in before.items():
        if value is None:
            overrides.pop(key, None)
        else:
            overrides[key] = value


def sign_up(api: TestClient) -> None:
    body = {"email": "ana@example.com", "password": "cavalo bateria grampo correto"}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def test_each_asset_comes_with_and_without_income(api: TestClient, market: None) -> None:
    """Quem nunca lançou nada também compara: a conta não usa a carteira."""
    sign_up(api)

    response = api.get("/market/side-by-side?code=itsa4&code=VALE3&code=AAPL", headers=WEB)

    assert response.status_code == 200, response.text
    data = response.json()
    itsa, vale, apple = data["items"]
    # 1 de provento sobre 10: parado no preço, 10% com o provento reinvestido.
    assert (itsa["total"], itsa["price_total"]) == ("10.00", "0.00")
    assert (itsa["paid_12m"], itsa["yield_pct"], itsa["last_close"]) == ("1", "10.00", "10")
    assert (vale["total"], vale["price_total"], vale["yield_pct"]) == ("10.00", "10.00", "0.00")
    assert (apple["currency"], apple["total"], apple["volatility_pct"]) == ("USD", "0.00", "0.00")
    assert len(itsa["values"]) == len(data["days"]) == len(itsa["price_values"])
    assert itsa["values"][0] == "100.0000"


def test_an_asset_without_the_whole_answer_comes_empty(api: TestClient, market: None) -> None:
    sign_up(api)

    items = api.get("/market/side-by-side?code=FAIL3&code=NADA3", headers=WEB).json()["items"]

    for item in items:
        assert (item["last_close"], item["total"], item["yield_pct"]) == (None, None, None)


def test_side_by_side_needs_login_and_the_web_header(api: TestClient, market: None) -> None:
    assert api.get("/market/side-by-side?code=ITSA4", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/market/side-by-side?code=ITSA4").status_code == 403


@pytest.mark.parametrize(
    "query",
    ["", "code=%5EBVSP", "code=ITSA4&years=0", "&".join(f"code=AAA{n}" for n in range(11))],
)
def test_side_by_side_refuses_a_bad_request(api: TestClient, market: None, query: str) -> None:
    sign_up(api)

    assert api.get(f"/market/side-by-side?{query}", headers=WEB).status_code == 422
