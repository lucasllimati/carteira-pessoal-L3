"""`GET /portfolio/returns`: rentabilidade contra CDI, IPCA e Ibovespa (ADR 0015)."""

from collections.abc import Iterator, Mapping
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from types import SimpleNamespace
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import (
    get_inflation_provider,
    get_ptax_provider,
    get_rate_provider,
    get_selic_provider,
    today,
)
from carteira.api.routes.market import get_public_history_provider
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.domain.calendar import YearMonth
from carteira.domain.market import Quote
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 4, 2)
RISE = date(2026, 2, 2)  # ITSA4 e o Ibovespa sobem 10% a partir daqui


class FakeHistory:
    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        base = {
            "ITSA4": Decimal(10),
            "^BVSP": Decimal(100000),
            "^IFIX": Decimal(3000),
            "VOO": Decimal(500),
            "BRL=X": Decimal(5),
            "^GSPC": Decimal(4000),
        }
        return {
            ticker: {
                start + timedelta(days=i): base.get(ticker, Decimal(1))
                * (Decimal("1.1") if start + timedelta(days=i) >= RISE else 1)
                for i in range((end - start).days + 1)
                if (start + timedelta(days=i)).weekday() < 5
            }
            for ticker, (_currency, start, end) in requests.items()
        }


class NoQuotes:
    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        return {}


class FakeCdi:
    def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]:
        return {
            start + timedelta(days=i): Decimal("0.05")
            for i in range((end - start).days + 1)
            if (start + timedelta(days=i)).weekday() < 5
        }


class FakeSelic:
    def daily_selic(self, start: date, end: date) -> dict[date, Decimal]:
        return dict.fromkeys(FakeCdi().daily_cdi(start, end), Decimal("0.06"))


class FakeIpca:
    def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]:
        return {YearMonth(2026, 2): Decimal("0.5"), YearMonth(2026, 3): Decimal("0.3")}


class FakePtax:
    """R$ 5,00 por dólar até a alta e R$ 5,50 depois; só dias úteis."""

    asked: ClassVar[list[tuple[date, date]]] = []

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        FakePtax.asked.append((start, end))
        return {
            start + timedelta(days=i): Decimal("5.5")
            if start + timedelta(days=i) >= RISE
            else Decimal(5)
            for i in range((end - start).days + 1)
            if (start + timedelta(days=i)).weekday() < 5
        }


class NoPtax:
    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        return {}


@pytest.fixture
def fakes(api: TestClient) -> Iterator[None]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = FakeHistory
    overrides[get_quote_provider] = NoQuotes
    overrides[get_rate_provider] = FakeCdi
    overrides[get_selic_provider] = FakeSelic
    overrides[get_inflation_provider] = FakeIpca
    overrides[get_ptax_provider] = FakePtax
    FakePtax.asked = []
    yield
    for dependency in (
        today,
        get_history_provider,
        get_quote_provider,
        get_rate_provider,
        get_selic_provider,
        get_inflation_provider,
        get_ptax_provider,
    ):
        overrides.pop(dependency, None)


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def buy(
    api: TestClient, day: str, ticker: str, quantity: str, price: str, *, currency: str = "BRL"
) -> None:
    body = {
        "trade_date": day,
        "ticker": ticker,
        "side": "buy",
        "quantity": quantity,
        "unit_price": price,
        "currency": currency,
    }
    assert api.post("/trades", json=body, headers=WEB).status_code == 201


def returns(api: TestClient, query: str = "quotes=true") -> dict[str, object]:
    response = api.get(f"/portfolio/returns?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_returns_follow_the_price_and_sit_next_to_the_indexes(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    result = returns(api)

    totals = result["totals"]
    assert isinstance(totals, dict)
    assert (totals["portfolio"], totals["ibovespa"]) == ("10.00", "10.00")
    # IPCA de fevereiro e março depois de começar em janeiro
    assert totals["ipca"] == "0.80"
    assert Decimal(totals["selic"]) > Decimal(totals["cdi"]) > 0
    assert totals["ifix"] == "10.00"
    points = result["points"]
    assert isinstance(points, list)
    assert points[0]["portfolio"] == "100.0000"
    assert [m["month"] for m in result["months"]] == ["2026-01", "2026-02", "2026-03", "2026-04"]  # type: ignore[union-attr]


def test_each_year_sits_next_to_every_index(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2025-12-01", "ITSA4", "100", "10.00")

    whole = returns(api)["years"]
    period = returns(api, "quotes=true&since=2026-03-02")["years"]

    assert isinstance(whole, list)
    by_year = {y["year"]: y for y in whole}
    keys = ("portfolio", "ibovespa", "ifix", "dollar", "sp500", "ipca")
    # O S&P 500 em reais junta os 10% dele com os 10% do dólar.
    assert [by_year[2026][k] for k in keys] == ["10.00", "10.00", "10.00", "10.00", "21.00", None]
    assert [by_year[2025][k] for k in keys] == ["0.00", "0.00", "0.00", "0.00", "0.00", None]
    # A tabela é do histórico inteiro, qualquer que seja o período do gráfico.
    assert period == whole


def test_the_indexes_are_asked_once_even_with_a_period(
    api: TestClient, fakes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    buy(api, "2025-12-01", "ITSA4", "100", "10.00")
    asked: list[str] = []

    def no_answer(
        _self: FakeHistory, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        asked.extend(requests)
        return dict.fromkeys(requests)

    monkeypatch.setattr(FakeHistory, "daily_closes", no_answer)
    returns(api, "quotes=true&since=2026-03-02")

    # Sem resposta nada vai para o cache: uma segunda leitura esperaria o provedor de novo.
    assert asked.count("^BVSP") == 1


def test_a_year_has_no_index_without_quotes_and_only_the_sp500_in_dollars(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    buy(api, "2026-01-12", "VOO", "10", "500.00", currency="USD")

    plain = returns(api, "currency=BRL")["years"]
    dollars = returns(api, "currency=USD&quotes=true")["years"]

    assert isinstance(plain, list)
    assert isinstance(dollars, list)
    # IPCA não depende das cotações: fevereiro (0,5%) e março (0,3%).
    assert (plain[0]["ibovespa"], plain[0]["sp500"], plain[0]["ipca"]) == (None, None, "0.80")
    found = {k: dollars[0][k] for k in ("cdi", "ipca", "ibovespa", "dollar", "sp500")}
    assert found == {"cdi": None, "ipca": None, "ibovespa": None, "dollar": None, "sp500": "10.00"}


def test_a_new_contribution_is_not_counted_as_return(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    buy(api, "2026-03-02", "ITSA4", "100", "11.00")

    totals = returns(api)["totals"]

    assert totals["portfolio"] == "10.00"  # type: ignore[index]


def test_without_quotes_the_index_is_not_requested(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    result = returns(api, "")

    assert result["quotes_requested"] is False
    assert result["totals"]["ibovespa"] is None  # type: ignore[index]
    assert result["totals"]["portfolio"] == "0.00"  # type: ignore[index]


def test_in_dollars_there_are_no_brazilian_indexes(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")

    totals = returns(api, "currency=USD&quotes=true")["totals"]

    assert totals["portfolio"] == "10.00"  # type: ignore[index]
    brazilian = [totals[k] for k in ("cdi", "selic", "ipca", "ibovespa", "ifix")]  # type: ignore[index]
    assert brazilian == [None] * 5


def test_in_reais_the_dollar_and_the_sp500_converted_are_compared(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    result = returns(api, "quotes=true")

    totals = result["totals"]
    assert (totals["dollar"], totals["sp500"]) == ("10.00", "21.00")  # type: ignore[index]
    first = result["points"][0]  # type: ignore[index]
    assert (first["dollar"], first["sp500"]) == ("100.0000", "100.0000")


def test_in_dollars_the_sp500_is_compared_without_conversion(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")

    totals = returns(api, "currency=USD&quotes=true")["totals"]

    assert (totals["sp500"], totals["dollar"]) == ("10.00", None)  # type: ignore[index]


def test_without_quotes_the_foreign_indexes_stay_empty(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    totals = returns(api, "")["totals"]

    assert (totals["sp500"], totals["dollar"]) == (None, None)  # type: ignore[index]


def test_the_gain_in_reais_counts_the_rise_but_not_the_new_money(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")  # R$ 1.000
    buy(api, "2026-03-02", "ITSA4", "100", "11.00")  # aporte de R$ 1.100: não é ganho

    result = returns(api)

    months = result["months"]
    assert isinstance(months, list)
    assert [(m["month"], m["gain"], m["income"]) for m in months] == [
        ("2026-01", "0.00", "0.00"),
        ("2026-02", "100.00", "0.00"),  # subiu 10%
        ("2026-03", "0.00", "0.00"),
        ("2026-04", "0.00", "0.00"),
    ]
    years = result["years"]
    assert isinstance(years, list)
    assert [(y["year"], y["gain"]) for y in years] == [(2026, "100.00")]
    assert result["period_gain"] == {"gain": "100.00", "income": "0.00"}


def test_the_gain_of_a_period_starts_at_its_first_day(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    result = returns(api, "quotes=true&since=2026-03-02")

    assert result["period_gain"] == {"gain": "0.00", "income": "0.00"}


def test_another_person_sees_nothing_of_my_returns(api: TestClient, fakes: None) -> None:
    sign_up(api, "ana@example.com")
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    sign_up(api, "bia@example.com")

    result = returns(api)

    assert (result["points"], result["months"], result["totals"]) == ([], [], {})
    assert result["period_gain"] is None


def test_the_route_needs_the_web_client_header(api: TestClient, fakes: None) -> None:
    sign_up(api)

    assert api.get("/portfolio/returns").status_code == 403


def test_a_period_starts_again_at_100_but_the_months_keep_the_whole_history(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    result = returns(api, "quotes=true&since=2026-03-02")

    points = result["points"]
    assert isinstance(points, list)
    assert (points[0]["date"], points[0]["portfolio"]) == ("2026-03-02", "100.0000")
    assert result["totals"]["portfolio"] == "0.00"  # type: ignore[index]
    assert next(m["month"] for m in result["months"]) == "2026-01"  # type: ignore[union-attr]


def on(portfolio_id: object) -> dict[str, str]:
    return {**WEB, "x-carteira-portfolio": str(portfolio_id)}


def test_another_portfolio_of_mine_has_its_own_returns(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    second = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]

    response = api.get("/portfolio/returns?quotes=true", headers=on(second))

    assert response.status_code == 200
    assert response.json()["points"] == []


def test_someone_elses_portfolio_is_not_found(api: TestClient, fakes: None) -> None:
    sign_up(api, "ana@example.com")
    ana = api.get("/portfolios", headers=WEB).json()[0]["id"]
    sign_up(api, "bia@example.com")

    assert api.get("/portfolio/returns", headers=on(ana)).status_code == 404


def test_one_returns_per_person_at_a_time(api: TestClient, fakes: None) -> None:
    from carteira.api.report_gate import ReportBusyError, get_returns_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    api.app.dependency_overrides[get_returns_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/portfolio/returns", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_returns_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


@pytest.mark.parametrize("symbol", ["^BVSP", "^IFIX", "^GSPC", "BRL=X"])
def test_a_trade_cannot_use_the_index_symbol(api: TestClient, fakes: None, symbol: str) -> None:
    """Os índices ficam no cache global de fechamentos; ninguém pode lançar esses códigos."""
    sign_up(api)
    body = {
        "trade_date": "2026-01-12",
        "ticker": symbol,
        "side": "buy",
        "quantity": "1",
        "unit_price": "1.00",
    }

    assert api.post("/trades", json=body, headers=WEB).status_code == 422


def test_benchmarks_switched_off_send_nothing_out() -> None:
    off = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(settings=SimpleNamespace(benchmarks_enabled=False))
        )
    )

    assert get_inflation_provider(off) is None  # type: ignore[arg-type]
    assert get_rate_provider(off) is None  # type: ignore[arg-type]


def test_the_whole_portfolio_in_reais_adds_the_dollars_by_the_ptax_of_each_day(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")  # R$ 1.000 → R$ 1.100
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")  # R$ 2.500 → R$ 3.025

    result = returns(api, "quotes=true&combined=true")

    assert (result["combined"], result["fx_missing"]) == (True, False)
    # (1.100 + 3.025) ÷ (1.000 + 2.500): a alta do dólar conta em reais
    assert result["totals"]["portfolio"] == "17.86"  # type: ignore[index]
    assert result["totals"]["cdi"] is not None  # type: ignore[index]
    # Só reais continua igual
    assert returns(api)["totals"]["portfolio"] == "10.00"  # type: ignore[index]


def test_the_ptax_is_asked_in_a_fixed_window_not_from_my_first_trade(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")

    returns(api, "quotes=true&combined=true")

    assert FakePtax.asked == [(date(2001, 4, 1), TODAY)]


def test_without_dollars_the_ptax_is_not_asked(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    result = returns(api, "quotes=true&combined=true")

    assert result["totals"]["portfolio"] == "10.00"  # type: ignore[index]
    assert result["combined"] is False
    assert FakePtax.asked == []


def test_without_ptax_the_whole_portfolio_is_not_made_up(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")
    api.app.dependency_overrides[get_ptax_provider] = NoPtax  # type: ignore[attr-defined]

    result = returns(api, "quotes=true&combined=true")

    assert result["fx_missing"] is True
    assert (result["points"], result["totals"]) == ([], {})


def test_the_whole_portfolio_only_comes_in_reais(api: TestClient, fakes: None) -> None:
    sign_up(api)

    response = api.get("/portfolio/returns?currency=USD&combined=true", headers=WEB)

    assert response.status_code == 422


def test_another_person_sees_nothing_of_my_whole_portfolio(api: TestClient, fakes: None) -> None:
    sign_up(api, "ana@example.com")
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")
    sign_up(api, "bia@example.com")

    result = returns(api, "quotes=true&combined=true")

    assert (result["points"], result["months"], result["totals"]) == ([], [], {})
    assert result["fx_missing"] is False
    assert FakePtax.asked == []


CDB = {
    "name": "CDB Exemplo",
    "asset_class": "renda_fixa",
    "currency": "BRL",
    "first_entry": {"entry_date": "2026-01-12", "kind": "deposit", "amount": "1000.00"},
}
RESERVE = {
    "name": "Conta remunerada",
    "asset_class": "caixa",
    "currency": "BRL",
    "is_emergency_reserve": True,
    "first_entry": {"entry_date": "2026-01-12", "kind": "deposit", "amount": "1000.00"},
}


def holding(api: TestClient, payload: dict[str, object], balance: tuple[str, str]) -> None:
    response = api.post("/holdings", json=payload, headers=WEB)
    assert response.status_code == 201, response.text
    entry = {"entry_date": balance[0], "kind": "balance", "amount": balance[1]}
    created = api.post(f"/holdings/{response.json()['id']}/entries", json=entry, headers=WEB)
    assert created.status_code == 201, created.text


def test_the_whole_portfolio_adds_the_fixed_income_but_not_the_reserve(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    holding(api, CDB, ("2026-03-02", "1050.00"))
    holding(api, RESERVE, ("2026-03-02", "2000.00"))

    stocks = returns(api)
    whole = returns(api, "quotes=true&fixed_income=true")

    assert (stocks["totals"]["portfolio"], stocks["with_holdings"]) == ("10.00", False)  # type: ignore[index]
    # 2000 → 2100 com a alta de fevereiro → 2150 com o rendimento do CDB: +7,5%
    assert (whole["totals"]["portfolio"], whole["with_holdings"]) == ("7.50", True)  # type: ignore[index]


def test_another_person_fixed_income_stays_out_of_my_returns(api: TestClient, fakes: None) -> None:
    sign_up(api, "ana@example.com")
    holding(api, CDB, ("2026-03-02", "1500.00"))
    sign_up(api, "bia@example.com")
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    whole = returns(api, "quotes=true&fixed_income=true")

    assert whole["totals"]["portfolio"] == "10.00"  # type: ignore[index]


def test_the_fixed_income_of_another_portfolio_of_mine_stays_out(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    second = api.post("/portfolios", json={"name": "Acompanhamento"}, headers=WEB).json()["id"]
    created = api.post("/holdings", json=CDB, headers=on(second))
    assert created.status_code == 201, created.text

    whole = returns(api, "quotes=true&fixed_income=true")

    assert whole["totals"]["portfolio"] == "10.00"  # type: ignore[index]


def test_one_asset_has_its_own_return_next_to_the_indexes(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-05", "WEGE3", "10", "2.00")
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    itsa = returns(api, "quotes=true&ticker=itsa4")
    whole = returns(api)

    totals = itsa["totals"]
    assert isinstance(totals, dict)
    assert (totals["portfolio"], totals["ibovespa"]) == ("10.00", "10.00")
    # Só o ITSA4: a série começa na compra dele, não na do WEGE3.
    assert itsa["points"][0]["date"] == "2026-01-12"  # type: ignore[index]
    assert whole["points"][0]["date"] == "2026-01-05"  # type: ignore[index]
    assert returns(api, "quotes=true&ticker=PETR4")["points"] == []


def test_one_asset_never_mixes_with_the_whole_portfolio_or_fixed_income(
    api: TestClient, fakes: None
) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")

    for query in ("ticker=ITSA4&combined=true", "ticker=ITSA4&fixed_income=true", "ticker=%3C%3E"):
        response = api.get(f"/portfolio/returns?{query}", headers=WEB)
        assert response.status_code == 422, query


def test_another_person_never_sees_my_asset_return(api: TestClient, fakes: None) -> None:
    sign_up(api, "ana@example.com")
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")
    sign_up(api, "bia@example.com")

    assert returns(api, "quotes=true&ticker=ITSA4")["points"] == []


def test_one_class_has_its_own_return(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "ITSA4", "100", "10.00")  # sobe 10%
    buy(api, "2026-01-12", "MXRF11", "100", "1.00")
    buy(api, "2026-03-02", "MXRF11", "100", "1.10")  # compra nova não é ganho
    buy(api, "2026-01-12", "VOO", "1", "500.00", currency="USD")  # sobe 10% e o dólar, 10%

    funds = returns(api, "quotes=true&asset_class=fiis")

    assert funds["totals"]["portfolio"] == "10.00"  # type: ignore[index]
    assert funds["totals"]["ifix"] == "10.00"  # type: ignore[index]
    assert funds["period_gain"]["gain"] == "10.00"  # type: ignore[index]
    FakePtax.asked = []
    same = returns(api, "quotes=true&combined=true&asset_class=fiis")
    assert (same["combined"], same["totals"]) == (False, funds["totals"])
    assert FakePtax.asked == []  # a classe não tem dólar
    abroad = returns(api, "quotes=true&combined=true&asset_class=etfs_exterior")
    assert abroad["combined"] is True
    assert abroad["totals"]["portfolio"] == "21.00"  # type: ignore[index]
    assert returns(api, "quotes=true&asset_class=etfs")["points"] == []


def test_a_class_i_created_is_apart_from_its_base(api: TestClient, fakes: None) -> None:
    sign_up(api)
    buy(api, "2026-01-12", "MXRF11", "100", "1.00")
    created = api.post(
        "/allocation/classes",
        json={"name": "Papel", "currency": "BRL", "base_class": "fiis"},
        headers=WEB,
    ).json()["id"]
    body = {"asset_class": "fiis", "custom_class_id": created}
    assert api.put("/assets/MXRF11", json=body, headers=WEB).status_code == 200
    url = f"quotes=true&asset_class=fiis&custom_class={created}"

    assert returns(api, "quotes=true&asset_class=fiis")["points"] == []
    assert returns(api, url)["totals"]["portfolio"] == "10.00"  # type: ignore[index]
    assert returns(api, f"{url}&combined=true")["totals"]["portfolio"] == "10.00"  # type: ignore[index]
    sign_up(api, "bia@example.com")
    assert api.get(f"/portfolio/returns?{url}", headers=WEB).status_code == 404


@pytest.mark.parametrize(
    "query",
    [
        "asset_class=stocks",
        "asset_class=fiis&fixed_income=true",
        "asset_class=fiis&ticker=MXRF11",
        "asset_class=nada",
        "custom_class=6f1c2a52-8f5e-4c4b-9a55-0a6f3a0b7c11",
    ],
)
def test_a_class_that_does_not_fit_is_refused(api: TestClient, fakes: None, query: str) -> None:
    sign_up(api)

    assert api.get(f"/portfolio/returns?{query}", headers=WEB).status_code == 422


class FakePublic:
    """PETR4 desdobra 1 para 2 em 10/3; o resto não tem evento. FAIL3 não responde."""

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        kinds = {"FAIL3": None, "PETR4": [(date(2026, 3, 10), Fraction(2))]}
        return {code: kinds.get(code, []) for code in assets}

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        return {code: [] for code in requests}


@pytest.fixture
def public(api: TestClient, fakes: None) -> Iterator[None]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_public_history_provider] = FakePublic
    yield
    overrides.pop(get_public_history_provider, None)


def test_chosen_assets_sit_next_to_the_portfolio(api: TestClient, public: None) -> None:
    sign_up(api)
    buy(api, "2025-12-01", "ITSA4", "100", "10.00")

    result = returns(api, "quotes=true&compare=vale3&compare=BTC-USD&compare=BTC&compare=PETR4")

    assets = result["assets"]
    assert isinstance(assets, list)
    # O bitcoin tem preço em dólar: os 10% dele com os 10% do dólar.
    assert [(a["code"], a["total"]) for a in assets] == [
        ("VALE3", "10.00"),
        ("BTC", "21.00"),
        ("PETR4", "120.00"),
    ]
    assert len(assets[0]["values"]) == len(result["points"])  # type: ignore[arg-type]
    assert assets[0]["values"][0] == "100.0000"
    assert assets[0]["years"] == [{"year": 2025, "pct": "0.00"}, {"year": 2026, "pct": "10.00"}]


def test_a_brazilian_asset_next_to_a_dollar_portfolio(api: TestClient, public: None) -> None:
    sign_up(api)
    buy(api, "2025-12-01", "VOO", "1", "500.00", currency="USD")

    result = returns(api, "currency=USD&quotes=true&compare=VALE3&compare=AAPL")

    # A ação subiu os mesmos 10% que o dólar: em dólar, ficou no lugar.
    assert [a["total"] for a in result["assets"]] == ["0.00", "10.00"]  # type: ignore[union-attr]


def test_an_asset_without_the_whole_answer_does_not_compare(api: TestClient, public: None) -> None:
    sign_up(api)
    buy(api, "2025-12-01", "ITSA4", "100", "10.00")

    asset = returns(api, "quotes=true&compare=FAIL3")["assets"][0]  # type: ignore[index]

    assert (asset["total"], asset["years"], set(asset["values"])) == (None, [], {None})


def test_without_quotes_no_asset_is_asked(api: TestClient, public: None) -> None:
    sign_up(api)
    buy(api, "2025-12-01", "ITSA4", "100", "10.00")

    result = returns(api, "currency=BRL&compare=VALE3")

    assert result["assets"] == []


@pytest.mark.parametrize(
    "query", ["compare=A1&compare=A2&compare=A3&compare=A4", "compare=%5EBVSP", "compare="]
)
def test_too_many_or_invalid_codes_are_refused(api: TestClient, public: None, query: str) -> None:
    sign_up(api)

    response = api.get(f"/portfolio/returns?quotes=true&{query}", headers=WEB)

    assert response.status_code == 422
