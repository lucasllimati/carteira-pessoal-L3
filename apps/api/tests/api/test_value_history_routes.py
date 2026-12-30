"""Série do valor da carteira (banco real, provedores falsos, sem rede)."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import get_inflation_provider, get_rate_provider, today
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.domain.calendar import YearMonth
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 4, 2)
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
        "12/02/2026;MXRF11;compra;100;10,00;0;BRL",
        "20/03/2026;VOO;compra;1;500,00;0;USD",
    ]
).encode()


CARNIVAL = date(2026, 2, 16)  # segunda de Carnaval: sem pregão


class FakeHistory:
    """Fechamento de 11 todo dia para ITSA4 e 9 para MXRF11 (sem pregão no Carnaval)."""

    def __init__(self) -> None:
        self.asked: list[dict[str, tuple[Currency, date, date]]] = []
        # Ativo com histórico curto (IPO recente ou provedor que falhou no começo).
        self.starts: dict[str, date] = {}

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(dict(requests))
        price = {"ITSA4": Decimal(11), "MXRF11": Decimal(9)}
        return {
            ticker: {
                start + timedelta(days=i): price.get(ticker, Decimal(1))
                for i in range((end - start).days + 1)
                if start + timedelta(days=i) != CARNIVAL
                and start + timedelta(days=i) >= self.starts.get(ticker, start)
            }
            for ticker, (_currency, start, end) in requests.items()
        }


class FakeQuotes:
    def __init__(self) -> None:
        self.requested: dict[str, Currency] = {}

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        self.requested = dict(tickers)
        return {
            "ITSA4": Quote(
                ticker="ITSA4",
                price=Money(Decimal(12), Currency.BRL),
                day_change_pct=Decimal("1.5"),
                as_of=datetime(2026, 4, 2, 15, tzinfo=UTC),
            )
        }


@pytest.fixture
def fakes(api: TestClient) -> Iterator[tuple[FakeHistory, FakeQuotes]]:
    history, quotes = FakeHistory(), FakeQuotes()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = lambda: history
    overrides[get_quote_provider] = lambda: quotes
    # Sem o Banco Central: nenhum teste daqui sai para a rede.
    overrides[get_rate_provider] = overrides[get_inflation_provider] = lambda: None
    yield history, quotes
    for dependency in (
        today,
        get_history_provider,
        get_quote_provider,
        get_rate_provider,
        get_inflation_provider,
    ):
        overrides.pop(dependency, None)


def login_with_portfolio(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text


def by_date(points: list[dict[str, object]]) -> dict[str, dict[str, object]]:
    return {str(p["date"]): p for p in points}


def series(api: TestClient, query: str = "quotes=true") -> list[dict[str, object]]:
    response = api.get(f"/portfolio/value-history?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()["points"]  # type: ignore[no-any-return]


def test_series_has_every_trading_day_and_today_with_market_value_from_closes(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """Um ponto por pregão (dias úteis com fechamento; o Carnaval sai) e hoje."""
    login_with_portfolio(api)

    points = series(api)

    days = [str(p["date"]) for p in points]
    weekdays = [
        str(date(2026, 1, 12) + timedelta(days=n))
        for n in range((date(2026, 4, 1) - date(2026, 1, 12)).days + 1)
        if (date(2026, 1, 12) + timedelta(days=n)).weekday() < 5
        and date(2026, 1, 12) + timedelta(days=n) != CARNIVAL
    ]
    assert days == [*weekdays, "2026-04-02"]
    by = by_date(points)
    assert (by["2026-01-30"]["invested"], by["2026-01-30"]["market_value"]) == (
        "1000.00",
        "1100.00",
    )
    # ITSA4 1.100 + MXRF11 900
    assert (by["2026-02-27"]["invested"], by["2026-02-27"]["market_value"]) == (
        "2000.00",
        "2000.00",
    )
    # hoje: ITSA4 na cotação de agora (12)
    assert (by["2026-04-02"]["invested"], by["2026-04-02"]["market_value"]) == (
        "2000.00",
        "2100.00",
    )


def test_each_point_has_the_capital_gain_if_sold(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """Ganho de capital (se vendesse): valor de mercado menos o aplicado, e o percentual."""
    login_with_portfolio(api)

    by = by_date(series(api))

    assert (by["2026-01-30"]["gain"], by["2026-01-30"]["gain_pct"]) == ("100.00", "10.00")
    assert (by["2026-02-27"]["gain"], by["2026-02-27"]["gain_pct"]) == ("0.00", "0.00")
    assert (by["2026-04-02"]["gain"], by["2026-04-02"]["gain_pct"]) == ("100.00", "5.00")


def test_filter_by_class_and_currency(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)

    fiis = series(api, "quotes=true&asset_class=fiis")
    dollars = series(api, "currency=USD")

    assert fiis[0]["date"] == "2026-02-12"
    assert {p["invested"] for p in fiis} == {"1000.00"}
    assert dollars[0]["date"] == "2026-03-20"
    assert {p["invested"] for p in dollars} == {"500.00"}
    bad = api.get("/portfolio/value-history?currency=BRL&asset_class=stocks", headers=WEB)
    assert bad.status_code == 422


def test_filter_by_one_asset(api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]) -> None:
    login_with_portfolio(api)

    itsa = by_date(series(api, "quotes=true&ticker=itsa4"))

    assert (itsa["2026-02-27"]["invested"], itsa["2026-02-27"]["market_value"]) == (
        "1000.00",
        "1100.00",
    )
    assert itsa["2026-02-27"]["quantity"] == "100"
    assert series(api)[0]["quantity"] is None  # várias posições: a soma não diz nada
    assert series(api, "quotes=true&ticker=PETR4") == []
    assert series(api, "quotes=true&ticker=MXRF11&asset_class=acoes") == []
    bad = api.get("/portfolio/value-history?ticker=n%C3%A3o%20vale", headers=WEB)
    assert bad.status_code == 422


def test_each_point_has_the_new_money_so_far(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)

    by = by_date(series(api))

    # Compras de ITSA4 (10/01) e MXRF11 (12/02); o VOO é em dólar e fica de fora.
    assert by["2026-01-30"]["contributed"] == "1000.00"
    assert by["2026-04-02"]["contributed"] == "2000.00"


def test_without_quotes_nothing_leaves_and_not_even_the_cache_is_read(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    history, quotes = fakes
    login_with_portfolio(api)

    cold = series(api, "")
    series(api)  # com permissão: completa o cache
    warm = series(api, "")

    # Sem o opt-in, vale o custo: o cache global não revela o que outra pessoa consultou.
    assert (cold[0]["market_value"], cold[0]["without_price"]) == ("1000.00", 1)
    assert (warm[0]["market_value"], warm[0]["without_price"]) == ("1000.00", 1)
    assert len(history.asked) == 1
    assert set(quotes.requested) == {"ITSA4", "MXRF11"}


def test_series_has_a_cap_on_the_number_of_assets(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes], monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import value_history  # noqa: PLC0415

    monkeypatch.setattr(value_history, "MAX_SERIES_TICKERS", 1)
    login_with_portfolio(api)

    response = api.get("/portfolio/value-history?currency=BRL", headers=WEB)

    assert response.status_code == 422
    assert "até 1 ativos" in response.json()["detail"]


def test_quotes_need_the_web_header_and_login(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    assert api.get("/portfolio/value-history", headers=WEB).status_code == 401
    login_with_portfolio(api)

    assert api.get("/portfolio/value-history?quotes=true").status_code == 403


def test_income_received_accumulates_in_the_series(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)
    body = {"pay_date": "2026-02-15", "ticker": "ITSA4", "kind": "dividendo", "amount": "7.50"}
    api.post("/income", json=body, headers=WEB)

    by = by_date(series(api))

    assert by["2026-02-13"]["income"] == "0.00"
    assert by["2026-02-17"]["income"] == "7.50"  # recebido no domingo 15/02
    assert by["2026-04-02"]["income"] == "7.50"


def test_another_user_never_sees_my_series(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert series(api) == []
    assert series(api, "quotes=true&ticker=ITSA4") == []


def test_position_shows_the_quote_against_the_average_cost(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)

    data = api.get("/portfolio?quotes=true", headers=WEB).json()

    rows = {p["ticker"]: p for p in data["positions"]}
    assert rows["ITSA4"]["price_vs_average_pct"] == "20.00"
    assert rows["MXRF11"]["price_vs_average_pct"] is None


def test_pending_cost_hides_the_comparison_with_the_average(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)
    bonus = {"event_date": "2026-03-01", "ticker": "ITSA4", "kind": "bonus", "quantity": "10"}
    assert api.post("/corporate-events", json=bonus, headers=WEB).status_code == 201

    data = api.get("/portfolio?quotes=true", headers=WEB).json()

    itsa = {p["ticker"]: p for p in data["positions"]}["ITSA4"]
    assert itsa["cost_pending"] is True
    assert itsa["price_vs_average_pct"] is None


def test_days_before_the_first_known_close_stay_in_the_series(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """Só parte dos ativos tem preço no começo: os dias úteis antes do primeiro fechamento
    conhecido continuam (não são feriado), com o aplicado desde a compra."""
    history, _ = fakes
    history.starts = {"ITSA4": date(2026, 3, 2), "MXRF11": date(2026, 3, 2)}
    login_with_portfolio(api)

    by = by_date(series(api))

    assert by["2026-01-12"]["invested"] == "1000.00"
    assert "2026-02-02" in by
    assert CARNIVAL.isoformat() in by  # antes do primeiro preço não se sabe se foi feriado


def test_the_series_always_needs_the_web_header(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)

    assert api.get("/portfolio/value-history").status_code == 403


def test_one_series_per_person_at_a_time(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    from carteira.api.report_gate import ReportBusyError, get_series_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    login_with_portfolio(api)
    api.app.dependency_overrides[get_series_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/portfolio/value-history", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_series_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


def contributions(api: TestClient, query: str) -> dict[str, object]:
    response = api.get(f"/portfolio/contributions?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_contributions_show_where_the_result_came_from(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """Ganho de cada ativo no ano, com a classe: ITSA4 na cotação de agora (12), MXRF11
    no último fechamento (9), comprados por 1.000 cada em 2026."""
    login_with_portfolio(api)
    body = {"pay_date": "2026-02-27", "ticker": "MXRF11", "kind": "rendimento", "amount": "8.00"}
    assert api.post("/income", json=body, headers=WEB).status_code == 201

    data = contributions(api, "year=2026&quotes=true")

    assert (data["start"], data["end"]) == ("2025-12-31", "2026-04-02")
    rows = {r["ticker"]: r for r in data["assets"]}  # type: ignore[attr-defined]
    assert set(rows) == {"ITSA4", "MXRF11"}  # o VOO é em dólar
    assert rows["ITSA4"] == {
        "ticker": "ITSA4",
        "asset_class": "acoes",
        "custom_class": None,
        "start": "0.00",
        "end": "1200.00",
        "money_in": "1000.00",
        "income": "0.00",
        "gain": "200.00",
        "above_cdi": None,  # sem o Banco Central
        "above_ipca": None,
    }
    assert (rows["MXRF11"]["asset_class"], rows["MXRF11"]["gain"]) == ("fiis", "-92.00")


def test_contributions_in_dollars_and_since_the_beginning(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)

    data = contributions(api, "currency=USD&quotes=true")

    assert (data["year"], data["start"]) == (None, None)
    assert [(r["ticker"], r["gain"]) for r in data["assets"]] == [("VOO", "-499.00")]  # type: ignore[attr-defined]


def test_contributions_since_a_day(api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]) -> None:
    """Do fim do dia escolhido até hoje: o resumo da semana."""
    login_with_portfolio(api)

    data = contributions(api, "since=2026-03-26&quotes=true")

    assert (data["year"], data["start"], data["end"]) == (None, "2026-03-26", "2026-04-02")
    rows = {r["ticker"]: (r["start"], r["end"], r["gain"]) for r in data["assets"]}  # type: ignore[attr-defined]
    # ITSA4: fechamento 11 no dia e cotação 12 agora; MXRF11 parado em 9.
    assert rows == {
        "ITSA4": ("1100.00", "1200.00", "100.00"),
        "MXRF11": ("900.00", "900.00", "0.00"),
    }


@pytest.mark.parametrize(
    "query", ["since=2026-04-02", "since=1899-12-31", "since=2026-01-05&year=2026"]
)
def test_contributions_need_a_past_day_and_not_a_year_too(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes], query: str
) -> None:
    login_with_portfolio(api)

    assert api.get(f"/portfolio/contributions?{query}", headers=WEB).status_code == 422


def test_contributions_of_a_year_not_started_are_refused(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api)

    assert api.get("/portfolio/contributions?year=2027", headers=WEB).status_code == 422


def test_another_user_never_sees_my_contributions(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """As duas pessoas têm carteira e proventos: cada uma só vê os próprios números."""
    login_with_portfolio(api, "ana@example.com")
    body = {"pay_date": "2026-02-27", "ticker": "ITSA4", "kind": "dividendo", "amount": "50.00"}
    assert api.post("/income", json=body, headers=WEB).status_code == 201
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)
    trade = {
        "trade_date": "2026-03-02",
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "10",
        "unit_price": "11.00",
        "fees": "0",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201

    rows = contributions(api, "year=2026&quotes=true")["assets"]

    # Bia: 10 x 12 (cotação de agora) - 110, sem o provento nem as compras da Ana.
    assert rows == [
        {
            "ticker": "ITSA4",
            "asset_class": "acoes",
            "custom_class": None,
            "start": "0.00",
            "end": "120.00",
            "money_in": "110.00",
            "income": "0.00",
            "gain": "10.00",
            "above_cdi": None,
            "above_ipca": None,
        }
    ]


def test_contributions_without_quotes_never_read_the_cache(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    history, quotes = fakes
    login_with_portfolio(api)

    cold = contributions(api, "year=2026")
    contributions(api, "year=2026&quotes=true")  # com permissão: completa o cache
    warm = contributions(api, "year=2026")

    # Sem o opt-in, vale o custo: o cache global não revela o que outra pessoa consultou.
    for data in (cold, warm):
        ends = {r["ticker"]: r["end"] for r in data["assets"]}  # type: ignore[attr-defined]
        assert ends == {"ITSA4": "1000.00", "MXRF11": "1000.00"}
    assert len(history.asked) == 1
    assert set(quotes.requested) == {"ITSA4", "MXRF11"}


def test_contributions_have_a_cap_on_the_number_of_assets(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes], monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import value_history  # noqa: PLC0415

    monkeypatch.setattr(value_history, "MAX_SERIES_TICKERS", 1)
    login_with_portfolio(api)

    response = api.get("/portfolio/contributions", headers=WEB)

    assert response.status_code == 422
    assert "até 1 ativos" in response.json()["detail"]


def test_one_contributions_request_per_person_at_a_time(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    from carteira.api.report_gate import (  # noqa: PLC0415
        ReportBusyError,
        get_contributions_gate,
    )

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    login_with_portfolio(api)
    api.app.dependency_overrides[get_contributions_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/portfolio/contributions", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_contributions_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429


def test_contributions_need_login_and_the_web_header(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    assert api.get("/portfolio/contributions", headers=WEB).status_code == 401
    login_with_portfolio(api)

    assert api.get("/portfolio/contributions").status_code == 403


def test_contributions_do_not_take_the_series_slot(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """A Análise pede a evolução e as contribuições juntas: travas separadas, sem 429."""
    from carteira.api.report_gate import ReportBusyError, get_series_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    login_with_portfolio(api)
    api.app.dependency_overrides[get_series_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.get("/portfolio/contributions?year=2026", headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_series_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 200


def test_contributions_say_how_much_passed_the_cdi_and_inflation(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    class Cdi:
        def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]:
            days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
            return {day: Decimal("0.05") for day in days if day.weekday() < 5}

    class Ipca:
        def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]:
            return {YearMonth(2026, m): Decimal(0) for m in (1, 2, 3)}

    login_with_portfolio(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_rate_provider] = Cdi
    overrides[get_inflation_provider] = Ipca

    rows = {r["ticker"]: r for r in contributions(api, "year=2026&quotes=true")["assets"]}  # type: ignore[attr-defined]
    dollars = contributions(api, "currency=USD&quotes=true")["assets"]
    cold = contributions(api, "year=2026")["assets"]
    recent = contributions(api, "since=2026-03-31&quotes=true")["assets"]

    assert rows["ITSA4"]["above_ipca"] == rows["ITSA4"]["gain"]  # preços parados
    assert Decimal(0) < Decimal(rows["ITSA4"]["above_cdi"]) < Decimal(rows["ITSA4"]["gain"])
    assert all(r["above_cdi"] is None for r in [*dollars, *cold])  # type: ignore[index]
    # O IPCA de abril ainda não saiu: sem comparação, em vez de inflação zero.
    assert recent
    assert all(r["above_ipca"] is None for r in recent)  # type: ignore[index]


def monthly_gains(api: TestClient, query: str) -> list[dict[str, object]]:
    response = api.get(f"/portfolio/monthly-gains?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()["months"]  # type: ignore[no-any-return]


def test_monthly_gains_add_up_to_the_gain_of_the_year(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    """Cada mês começa onde o anterior terminou: somados, dão o ganho do ano inteiro."""
    login_with_portfolio(api)
    body = {"pay_date": "2026-02-27", "ticker": "MXRF11", "kind": "rendimento", "amount": "8.00"}
    assert api.post("/income", json=body, headers=WEB).status_code == 201

    months = monthly_gains(api, "months=12&quotes=true")

    assert months[-1]["month"] == "2026-04"  # o mês em curso, até hoje
    total: dict[str, Decimal] = {}
    for month in months:
        for row in month["assets"]:  # type: ignore[attr-defined]
            total[row["ticker"]] = total.get(row["ticker"], Decimal(0)) + Decimal(row["gain"])
    assert total == {"ITSA4": Decimal("200.00"), "MXRF11": Decimal("-92.00")}


def test_another_user_never_sees_my_monthly_gains(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes]
) -> None:
    login_with_portfolio(api, "ana@example.com")
    assert monthly_gains(api, "months=3&quotes=true")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert monthly_gains(api, "months=3&quotes=true") == []


@pytest.mark.parametrize("query", ["months=0", "months=25", "currency=EUR"])
def test_monthly_gains_refuse_a_bad_period(
    api: TestClient, fakes: tuple[FakeHistory, FakeQuotes], query: str
) -> None:
    login_with_portfolio(api)

    assert api.get(f"/portfolio/monthly-gains?{query}", headers=WEB).status_code == 422
