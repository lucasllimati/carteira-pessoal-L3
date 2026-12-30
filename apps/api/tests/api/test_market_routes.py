"""Indicadores do mercado na visão geral (banco real para o login, provedor falso)."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from fractions import Fraction

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from carteira.api.close_limit import (
    CloseLookupLimiter,
    get_fund_history_limiter,
    get_history_limiter,
)
from carteira.api.deps import today
from carteira.api.routes.market import (
    get_company_report_provider,
    get_fund_report_provider,
    get_market_provider,
    get_public_history_provider,
)
from carteira.api.routes.portfolio import get_history_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.company_report import CompanyReport, CompanyYear
from carteira.domain.portfolio.fund_report import FundReport, MonthlyBook, Vacancy

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
AS_OF = datetime(2026, 11, 19, 20, 5, tzinfo=UTC)
FIXED_SYMBOLS = {
    "BRL=X": Currency.BRL,
    "EURBRL=X": Currency.BRL,
    "^BVSP": Currency.BRL,
    "^GSPC": Currency.USD,
    "^DJI": Currency.USD,
    "^IXIC": Currency.USD,
    "BZ=F": Currency.USD,
    "GC=F": Currency.USD,
    "BTC-USD": Currency.USD,
}


def quote(symbol: str, price: str, currency: Currency, change: str | None) -> Quote:
    return Quote(
        ticker=symbol,
        price=Money(Decimal(price), currency),
        day_change_pct=None if change is None else Decimal(change),
        as_of=AS_OF,
    )


class FakeMarket:
    def __init__(self) -> None:
        self.requested: list[dict[str, Currency]] = []
        self.quotes = {
            "BRL=X": quote("BRL=X", "5.43214", Currency.BRL, "-0.3456"),
            "^BVSP": quote("^BVSP", "128765.4321", Currency.BRL, "0.737"),
            "GC=F": quote("GC=F", "2650.1", Currency.USD, None),
        }

    def get_symbols(self, symbols: Mapping[str, Currency]) -> dict[str, Quote]:
        self.requested.append(dict(symbols))
        return {s: q for s, q in self.quotes.items() if s in symbols}


@pytest.fixture
def market(api: TestClient) -> Iterator[FakeMarket]:
    fake = FakeMarket()
    api.app.dependency_overrides[get_market_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(get_market_provider, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient) -> None:
    response = api.post(
        "/auth/register", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert response.status_code == 201


def test_indicators_need_login(api: TestClient, market: FakeMarket) -> None:
    response = api.get("/market/indicators", headers=WEB)

    assert response.status_code == 401
    assert market.requested == []


def test_indicators_need_the_web_header(api: TestClient, market: FakeMarket) -> None:
    sign_up(api)

    assert api.get("/market/indicators").status_code == 403
    assert (
        api.get("/market/indicators", headers={**WEB, "sec-fetch-site": "cross-site"}).status_code
        == 403
    )
    assert market.requested == []


def test_indicators_have_strings_with_places_by_kind_and_nulls_without_quote(
    api: TestClient, market: FakeMarket
) -> None:
    sign_up(api)

    response = api.get("/market/indicators", headers=WEB)

    assert response.status_code == 200
    items = response.json()["items"]
    assert [i["key"] for i in items] == [
        "usd_brl",
        "eur_brl",
        "ibovespa",
        "sp500",
        "dow",
        "nasdaq",
        "brent",
        "gold",
        "bitcoin",
    ]
    assert items[0] == {
        "key": "usd_brl",
        "label": "Dólar",
        "kind": "currency",
        "unit": "R$",
        "value": "5.4321",
        "day_change_pct": "-0.35",
        "as_of": "2026-11-19T20:05:00Z",
    }
    assert (items[2]["value"], items[2]["day_change_pct"], items[2]["unit"]) == (
        "128765.43",
        "0.74",
        "pts",
    )
    assert (items[7]["value"], items[7]["day_change_pct"], items[7]["kind"]) == (
        "2650.10",
        None,
        "commodity",
    )
    assert items[1] == {
        "key": "eur_brl",
        "label": "Euro",
        "kind": "currency",
        "unit": "R$",
        "value": None,
        "day_change_pct": None,
        "as_of": None,
    }


def test_only_the_fixed_server_symbols_leave_whatever_the_request_says(
    api: TestClient, market: FakeMarket
) -> None:
    sign_up(api)

    api.get("/market/indicators?symbols=ITSA4&symbol=PETR4", headers=WEB)

    assert market.requested == [FIXED_SYMBOLS]


def test_provider_with_only_some_symbols_still_lists_every_indicator(
    api: TestClient, market: FakeMarket
) -> None:
    market.quotes = {"BTC-USD": quote("BTC-USD", "98765.125", Currency.USD, "2.5")}
    sign_up(api)

    items = api.get("/market/indicators", headers=WEB).json()["items"]

    assert len(items) == 9
    assert [i["key"] for i in items if i["value"] is not None] == ["bitcoin"]
    assert (items[8]["value"], items[8]["day_change_pct"]) == ("98765.12", "2.50")


def test_no_database_connection_is_held_while_the_provider_answers(
    api: TestClient, market: FakeMarket, engine: Engine
) -> None:
    held: list[int] = []
    answer = market.get_symbols

    def slow_provider(symbols: Mapping[str, Currency]) -> dict[str, Quote]:
        held.append(engine.pool.checkedout())  # type: ignore[attr-defined]  # QueuePool
        return answer(symbols)

    market.get_symbols = slow_provider  # type: ignore[method-assign]
    sign_up(api)

    assert api.get("/market/indicators", headers=WEB).status_code == 200
    assert held == [0]


@pytest.mark.parametrize("case", ["invalid", "expired", "logged_out"])
def test_indicators_refuse_a_session_that_is_not_valid(
    api: TestClient, market: FakeMarket, engine: Engine, case: str
) -> None:
    """O login de transação curta recusa como o `current_user_id` (mesmo 401)."""
    sign_up(api)
    if case == "invalid":
        api.cookies.clear()
        api.cookies.set("carteira_session", "token-inventado")
    elif case == "expired":
        with engine.begin() as connection:
            connection.execute(text("UPDATE sessions SET expires_at = now() - interval '1 day'"))
    else:
        stolen = api.cookies.get("carteira_session")
        assert api.post("/auth/logout", headers=WEB).status_code == 204
        api.cookies.set("carteira_session", stolen or "")

    response = api.get("/market/indicators", headers=WEB)

    assert response.status_code == 401
    assert response.json() == {"detail": "Faça login para continuar."}
    assert market.requested == []


class FakeHistory:
    def __init__(self) -> None:
        self.asked: list[str] = []
        self.splits_found = [(date(2020, 8, 31), Fraction(4))]
        self.dividends_by_code: dict[str, list[tuple[date, Decimal]]] = {
            "ZZZZ": [(date(2019, 5, 10), Decimal("4.00")), (date(2020, 11, 6), Decimal("0.80"))],
            "NEVR": [],
        }

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        self.asked += list(requests)
        return {ticker: self.dividends_by_code.get(ticker) for ticker in requests}

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        return dict.fromkeys(assets, self.splits_found)


@pytest.fixture
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake, limiter = FakeHistory(), CloseLookupLimiter(per_minute=3)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_public_history_provider] = lambda: fake
    overrides[get_history_limiter] = lambda: limiter
    yield fake
    overrides.pop(get_public_history_provider, None)
    overrides.pop(get_history_limiter, None)


HISTORY_URL = "/market/asset-history?ticker=zzzz&currency=USD"


def test_asset_history_needs_login_and_the_web_header(
    api: TestClient, history: FakeHistory
) -> None:
    assert api.get(HISTORY_URL, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(HISTORY_URL).status_code == 403
    assert history.asked == []


def test_asset_history_lists_income_and_splits(api: TestClient, history: FakeHistory) -> None:
    sign_up(api)

    response = api.get(HISTORY_URL, headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "ticker": "ZZZZ",
        "currency": "USD",
        "dividends": [
            {"ex_date": "2020-11-06", "per_share": "0.8"},
            {"ex_date": "2019-05-10", "per_share": "4"},
        ],
        "splits": [{"ex_date": "2020-08-31", "numerator": "4", "denominator": "1"}],
        "years": [
            {"year": 2020, "per_share": "0.8", "payments": 1},
            {"year": 2019, "per_share": "1", "payments": 1},
        ],
        "last_12_months": "0",
    }


def test_asset_history_failure_bad_code_and_limit(api: TestClient, history: FakeHistory) -> None:
    sign_up(api)

    def status(ticker: str) -> int:
        url = f"/market/asset-history?ticker={ticker}&currency=USD"
        return api.get(url, headers=WEB).status_code

    assert status("A/B") == 422  # nem chega ao provedor
    assert history.asked == []
    assert status("NEVR") == 200  # nunca pagou é uma resposta
    assert status("FAIL") == 503
    assert status("ZZZZ") == 200
    assert status("ZZZZ") == 429


def test_asset_history_with_absurd_splits_is_a_failure_not_a_crash(
    api: TestClient, history: FakeHistory
) -> None:
    sign_up(api)
    history.splits_found = [(date(2020, month, 1), Fraction(1, 10_000)) for month in range(1, 13)]

    assert api.get(HISTORY_URL, headers=WEB).status_code == 503


class FakeReports:
    def __init__(self) -> None:
        self.found: dict[str, FundReport] = {
            "ZZZZ": FundReport(
                date(2026, 11, 1),
                Decimal("9.2941554321"),
                Decimal("2000.555"),
                1000,
                Vacancy(date(2026, 9, 30), Decimal("91.80"), 19),
            )
        }

    def reports(self) -> dict[str, FundReport]:
        return self.found


@pytest.fixture
def reports(api: TestClient) -> Iterator[FakeReports]:
    fake = FakeReports()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_fund_report_provider] = lambda: fake
    yield fake
    overrides.pop(get_fund_report_provider, None)


def test_fund_reports_need_login_and_the_web_header(api: TestClient, reports: FakeReports) -> None:
    url = "/market/fund-reports?ticker=ZZZZ11"
    assert api.get(url, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(url).status_code == 403


def test_fund_reports_bring_only_what_the_regulator_has(
    api: TestClient, reports: FakeReports
) -> None:
    sign_up(api)

    query = "ticker=zzzz11&ticker=ZZZZ13&ticker=NADA11&ticker=A%2FB"
    response = api.get(f"/market/fund-reports?{query}", headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [
            {
                "ticker": "ZZZZ11",
                "reference": "2026-11-01",
                "book_value": "9.294155",
                "net_worth": "2000.56",
                "holders": 1000,
                "vacancy": {
                    "reference": "2026-09-30",
                    "percent": "91.80",
                    "buildings": 19,
                    "doubtful": True,
                },
                "vacancy_before": None,
            }
        ],
        "usual_month": "2026-11-01",
    }


def test_fund_reports_limit_and_failure(api: TestClient, reports: FakeReports) -> None:
    sign_up(api)
    many = "&".join(["ticker=ZZZZ11"] * 101)
    assert api.get(f"/market/fund-reports?{many}", headers=WEB).status_code == 422
    assert api.get("/market/fund-reports", headers=WEB).status_code == 422
    reports.found = {}
    assert api.get("/market/fund-reports?ticker=ZZZZ11", headers=WEB).status_code == 503


def test_the_place_of_a_fund_counts_only_the_ones_that_still_report(
    api: TestClient, reports: FakeReports
) -> None:
    sign_up(api)
    now, old = date(2026, 11, 1), date(2024, 1, 1)
    reports.found |= {
        "MAIS": FundReport(now, Decimal(10), Decimal(9000), 500),
        "SEMN": FundReport(now, Decimal(10), None, None),
        "VELH": FundReport(old, Decimal(10), Decimal(99000), 9000),
    }

    found = api.get("/market/fund-places?ticker=zzzz11", headers=WEB).json()

    assert found == {
        "ticker": "ZZZZ11",
        "net_worth": {"place": 2, "total": 2},
        "holders": {"place": 1, "total": 2},
    }
    unknown = api.get("/market/fund-places?ticker=NADA11", headers=WEB).json()
    assert (unknown["net_worth"], unknown["holders"]) == (None, None)


class FakeBalances:
    def __init__(self) -> None:
        self.found = {
            "ZZZZ": CompanyReport(date(2026, 9, 30), Decimal("10.00004"), Decimal("-1.5")),
            "TAEE": CompanyReport(date(2026, 9, 30), Decimal(8), None),
        }

    def reports(self) -> dict[str, CompanyReport]:
        return self.found

    def histories(self) -> dict[str, tuple[CompanyYear, ...]]:
        years = (CompanyYear(2025, Decimal(9000), Decimal("-400")),)
        return {"ZZZZ": years} if self.found else {}


@pytest.fixture
def balances(api: TestClient) -> Iterator[FakeBalances]:
    fake = FakeBalances()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_company_report_provider] = lambda: fake
    yield fake
    overrides.pop(get_company_report_provider, None)


def test_company_reports_per_share_and_per_unit(api: TestClient, balances: FakeBalances) -> None:
    url = "/market/company-reports?ticker=zzzz4&ticker=TAEE11&ticker=ZZZZ11&ticker=NADA3&ticker=A/B"
    assert api.get(url, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(url).status_code == 403

    response = api.get(url, headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [
            {"ticker": "TAEE11", "reference": "2026-09-30", "book_value": "24", "profit": None},
            {"ticker": "ZZZZ4", "reference": "2026-09-30", "book_value": "10", "profit": "-1.5"},
        ]
    }
    balances.found = {}
    assert api.get(url, headers=WEB).status_code == 503


def test_company_history_of_the_whole_company(api: TestClient, balances: FakeBalances) -> None:
    url = "/market/company-history?ticker=zzzz4"
    assert api.get(url, headers=WEB).status_code == 401
    sign_up(api)

    assert api.get(url, headers=WEB).json() == {
        "ticker": "ZZZZ4",
        "years": [{"year": 2025, "equity": "9000", "profit": "-400"}],
    }
    assert api.get("/market/company-history?ticker=NADA3", headers=WEB).json()["years"] == []
    balances.found = {}
    assert api.get(url, headers=WEB).status_code == 503


class FakeMonths:
    """Dois meses na CVM; o fechamento de cada dia é 9,00."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.books = {
            "ZZZZ": [
                MonthlyBook(date(2026, 1, 1), Decimal("100.004"), Decimal(1000), 9),
                MonthlyBook(date(2026, 2, 1), Decimal("10"), Decimal(1000), 10),
            ]
        }

    def histories(self) -> dict[str, list[MonthlyBook]]:
        return self.books

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked += list(requests)
        days = {date(2026, 1, 30): Decimal(80), date(2026, 2, 26): Decimal(8)}
        last = {date(2026, 2, 27): Decimal(9)}
        return {ticker: {**days, **last} for ticker in requests}


@pytest.fixture
def months(api: TestClient) -> Iterator[FakeMonths]:
    fake, limiter = FakeMonths(), CloseLookupLimiter(per_minute=2)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    chosen = {
        get_fund_report_provider: lambda: fake,
        get_history_provider: lambda: fake,
        get_fund_history_limiter: lambda: limiter,
        today: lambda: date(2026, 4, 2),
    }
    overrides.update(chosen)
    yield fake
    for dependency in chosen:
        overrides.pop(dependency, None)


FUND_URL = "/market/fund-history?ticker=zzzz11"


def test_fund_history_needs_login_and_the_web_header(api: TestClient, months: FakeMonths) -> None:
    assert api.get(FUND_URL, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(FUND_URL).status_code == 403


def test_fund_history_has_the_last_close_of_each_month_in_todays_units(
    api: TestClient, months: FakeMonths
) -> None:
    sign_up(api)

    response = api.get(f"{FUND_URL}&quotes=true", headers=WEB)

    assert response.status_code == 200, response.text
    assert response.json() == {
        "ticker": "ZZZZ11",
        "quotes_requested": True,
        "months": [
            {
                "month": "2026-01",
                "book_value": "10.00",
                "price": "8.00",
                "price_to_book": "0.800",
                "holders": 9,
            },
            {
                "month": "2026-02",
                "book_value": "10.00",
                "price": "9.00",
                "price_to_book": "0.900",
                "holders": 10,
            },
        ],
        "average_price_to_book": "0.850",
    }


def test_fund_history_without_quotes_sends_nothing_out(api: TestClient, months: FakeMonths) -> None:
    sign_up(api)

    body = api.get(FUND_URL, headers=WEB).json()

    assert months.asked == []
    assert [m["price_to_book"] for m in body["months"]] == [None, None]
    assert body["average_price_to_book"] is None


def test_fund_history_unknown_fund_limit_and_failure(api: TestClient, months: FakeMonths) -> None:
    sign_up(api)
    other = api.get("/market/fund-history?ticker=ITSA4&quotes=true", headers=WEB)
    assert (other.status_code, other.json()["months"]) == (200, [])
    codes = [api.get(f"{FUND_URL}&quotes=true", headers=WEB).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    months.books = {}
    assert api.get(FUND_URL, headers=WEB).status_code == 503


def test_fund_averages_of_many_funds_in_one_go(api: TestClient, months: FakeMonths) -> None:
    url = "/market/fund-averages?ticker=zzzz11&ticker=NADA11&ticker=ITSA4&ticker=ZZZZ11"
    assert api.get(url, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get(url).status_code == 403

    without = api.get(url, headers=WEB).json()
    assert (without["items"][0]["average_price_to_book"], months.asked) == (None, [])
    assert api.get(f"{url}&quotes=true", headers=WEB).json() == {
        "quotes_requested": True,
        "items": [
            {
                "ticker": "ZZZZ11",
                "average_price_to_book": "0.850",
                "months": 2,
                "book_change_12m": None,
            }
        ],
    }
    assert months.asked == ["ZZZZ11"]
    many = "&".join(["ticker=ZZZZ11"] * 61)
    assert api.get(f"/market/fund-averages?{many}", headers=WEB).status_code == 422
    codes = [api.get(f"{url}&quotes=true", headers=WEB).status_code for _ in range(2)]
    assert codes == [200, 429]
    months.books = {}
    assert api.get(url, headers=WEB).status_code == 503
