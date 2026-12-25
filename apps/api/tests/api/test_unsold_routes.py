"""`GET /portfolio/unsold`: só leitura, por pessoa, com fontes falsas."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.report_gate import ReportBusyError, get_income_check_gate
from carteira.api.routes.corporate_events import get_split_provider
from carteira.api.routes.income import get_dividend_provider
from carteira.api.routes.portfolio import get_quote_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 6, 1)
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "05/01/2025;ITSA4;compra;100;8,00;0;BRL",
        "10/03/2025;ITSA4;venda;100;10,00;0;BRL",
        "05/01/2025;SUMIU3;compra;10;8,00;0;BRL",
        "10/02/2025;SUMIU3;venda;10;9,00;0;BRL",
        "02/04/2025;TAEE11;compra;10;30,00;0;BRL",
        "02/04/2025;TAEE11;venda;10;31,00;0;BRL",
    ]
).encode()


class FakeMarket:
    def __init__(self) -> None:
        self.asked: list[str] = []
        self.since: set[date] = set()
        self.broken = False

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        self.asked += list(tickers)
        price = Money(Decimal("6.00"), Currency.BRL)
        return {"ITSA4": Quote("ITSA4", price, None, datetime(2026, 6, 1, tzinfo=UTC))}

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        self.since |= {start for _currency, start, _end in requests.values()}
        paid = None if self.broken else [(date(2025, 5, 2), Decimal("0.50"))]
        return dict.fromkeys(requests, paid)

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        return {ticker: [(date(2025, 8, 1), Fraction(2))] for ticker in assets}


@pytest.fixture
def market(api: TestClient) -> Iterator[FakeMarket]:
    fake = FakeMarket()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    providers = (get_quote_provider, get_dividend_provider, get_split_provider)
    for provider in providers:
        overrides[provider] = lambda: fake
    yield fake
    for dependency in (today, *providers):
        overrides.pop(dependency, None)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def test_compares_each_sale_with_keeping_the_shares(api: TestClient, market: FakeMarket) -> None:
    sign_up(api)
    sent = api.post("/imports", files={"file": ("l.csv", CSV, "text/csv")}, headers=WEB)
    assert sent.status_code == 201, sent.text

    response = api.get("/portfolio/unsold", headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [
            {
                "trade_date": "2025-03-10",
                "ticker": "ITSA4",
                "currency": "BRL",
                "quantity": "100",
                "proceeds": "1000.00",
                "quantity_now": "200",
                "value_now": "1200.00",
                "income": "50.00",
                "difference": "250.00",
            }
        ],
        "missing": ["SUMIU3"],
        "left_out": 0,
    }
    # Day trade fica fora, e o pedido não conta quando foi a venda.
    assert market.asked == ["ITSA4", "SUMIU3"]
    assert market.since == {date(2000, 1, 1)}


def test_half_an_answer_is_not_a_number(api: TestClient, market: FakeMarket) -> None:
    sign_up(api)
    api.post("/imports", files={"file": ("l.csv", CSV, "text/csv")}, headers=WEB)
    market.broken = True

    found = api.get("/portfolio/unsold", headers=WEB).json()

    assert (found["items"], found["missing"]) == ([], ["ITSA4", "SUMIU3"])


def test_only_my_sales_and_only_with_a_session(api: TestClient, market: FakeMarket) -> None:
    sign_up(api)
    api.post("/imports", files={"file": ("l.csv", CSV, "text/csv")}, headers=WEB)
    assert api.get("/portfolio/unsold").status_code == 403

    sign_up(api, "bia@example.com")
    assert api.get("/portfolio/unsold", headers=WEB).json()["items"] == []
    assert market.asked == []

    api.cookies.clear()
    assert api.get("/portfolio/unsold", headers=WEB).status_code == 401


@pytest.mark.parametrize(("per_user", "code"), [(True, 429), (False, 503)])
def test_one_search_at_a_time(
    api: TestClient, market: FakeMarket, *, per_user: bool, code: int
) -> None:
    class Busy:
        def slot(self, _user_id: object) -> object:
            raise ReportBusyError(per_user=per_user)

    sign_up(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_income_check_gate] = Busy
    try:
        assert api.get("/portfolio/unsold", headers=WEB).status_code == code
    finally:
        overrides.pop(get_income_check_gate, None)
    assert market.asked == []
