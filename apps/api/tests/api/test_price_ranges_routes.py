"""Faixa de preço e gráficos pequenos de Posições (banco real, provedor falso, sem rede)."""

from collections.abc import Iterator, Mapping
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.adapters.persistence.repositories import PriceHistoryRepository
from carteira.api.deps import today
from carteira.api.report_gate import ReportBusyError, get_price_ranges_gate, get_series_gate
from carteira.api.routes.portfolio import get_history_provider
from carteira.domain.money import Currency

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
PRICES = {"ITSA4": Decimal(11), "MXRF11": Decimal(9), "TAEE11": Decimal(35), "VOO": Decimal(500)}


class FakeHistory:
    """Um fechamento fixo por ativo, todo dia pedido."""

    def __init__(self) -> None:
        self.asked: list[dict[str, tuple[Currency, date, date]]] = []

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(dict(requests))
        return {
            ticker: {
                start + timedelta(days=i): PRICES.get(ticker, Decimal(1))
                for i in range((end - start).days + 1)
            }
            for ticker, (_currency, start, end) in requests.items()
        }


@pytest.fixture
def history(api: TestClient) -> Iterator[FakeHistory]:
    fake = FakeHistory()
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: TODAY
    overrides[get_history_provider] = lambda: fake
    yield fake
    for dependency in (today, get_history_provider):
        overrides.pop(dependency, None)


def login_with_portfolio(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text


def watch(api: TestClient, ticker: str, currency: str = "BRL") -> None:
    body = {"currency": currency, "ceiling_price": None, "note": None}
    assert api.put(f"/watchlist/{ticker}", json=body, headers=WEB).status_code == 200


def ranges(api: TestClient, query: str = "currency=BRL&quotes=true") -> dict[str, object]:
    response = api.get(f"/portfolio/price-ranges?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def tickers(body: dict[str, object]) -> list[str]:
    return [item["ticker"] for item in body["items"]]  # type: ignore[attr-defined]


def test_the_windows_of_each_held_and_watched_asset(api: TestClient, history: FakeHistory) -> None:
    login_with_portfolio(api)
    watch(api, "TAEE11")

    body = ranges(api)

    assert body["quotes_requested"] is True
    assert body["currency"] == "BRL"
    assert tickers(body) == ["ITSA4", "MXRF11", "TAEE11"]
    itsa = body["items"][0]  # type: ignore[index]
    assert [w["days"] for w in itsa["windows"]] == [30, 60, 90, 120, 180, 365]
    for window in itsa["windows"]:
        assert window["unavailable"] is None
        # Sem zeros à direita (`plain`): a tela formata o dinheiro.
        assert window["average"] == "11"
        assert window["low"] == window["high"] == "11"
        assert window["sessions"] == window["days"]
    taee = body["items"][2]  # type: ignore[index]
    assert taee["windows"][0]["average"] == "35"


def test_dollar_assets_have_their_own_list(api: TestClient, history: FakeHistory) -> None:
    login_with_portfolio(api)
    watch(api, "AAPL", "USD")

    assert tickers(ranges(api, "currency=USD&quotes=true")) == ["AAPL", "VOO"]
    assert tickers(ranges(api, "currency=BRL&quotes=true")) == ["ITSA4", "MXRF11"]


def test_without_quotes_nothing_leaves_and_not_even_the_cache_is_read(
    api: TestClient, history: FakeHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    login_with_portfolio(api)
    ranges(api)  # com permissão: completa o cache
    asked = len(history.asked)
    reads: list[str] = []
    for name in ("closes_between", "last_closes_at", "coverages"):
        monkeypatch.setattr(
            PriceHistoryRepository, name, lambda *_a, _n=name, **_k: reads.append(_n) or {}
        )

    cold = ranges(api, "currency=BRL")

    # Sem o opt-in a lista vem vazia: o cache global não revela o que outra pessoa consultou.
    assert cold["items"] == []
    assert cold["quotes_requested"] is False
    assert len(history.asked) == asked
    assert reads == []  # nem o cache foi lido


def test_only_the_codes_go_to_the_provider_and_never_today(
    api: TestClient, history: FakeHistory
) -> None:
    login_with_portfolio(api)
    watch(api, "TAEE11")

    ranges(api)

    asked = history.asked[0]
    assert set(asked) == {"ITSA4", "MXRF11", "TAEE11"}
    assert all(end < TODAY for _currency, _start, end in asked.values())


def test_the_request_needs_login_and_the_web_header(api: TestClient, history: FakeHistory) -> None:
    assert api.get("/portfolio/price-ranges?quotes=true", headers=WEB).status_code == 401
    login_with_portfolio(api)

    assert api.get("/portfolio/price-ranges?quotes=true").status_code == 403
    assert api.get("/portfolio/price-ranges").status_code == 403


def test_another_user_never_sees_my_assets(api: TestClient, history: FakeHistory) -> None:
    login_with_portfolio(api, "ana@example.com")
    watch(api, "TAEE11")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert ranges(api)["items"] == []
    assert history.asked == []  # nem o código da Ana foi ao provedor no pedido da Bia


def test_another_user_with_her_own_list_does_not_get_mine(
    api: TestClient, history: FakeHistory
) -> None:
    login_with_portfolio(api, "ana@example.com")
    watch(api, "TAEE11")
    assert "TAEE11" in tickers(ranges(api))  # a Ana consulta: o cache global agora o tem
    login_with_portfolio(api, "bia@example.com")

    # O fechamento de TAEE11 está no cache, mas não na lista da Bia: não aparece para ela.
    assert tickers(ranges(api)) == ["ITSA4", "MXRF11"]


@pytest.mark.parametrize("route", ["price-ranges", "price-trends"])
def test_a_portfolio_of_another_user_in_the_header_is_not_found(
    api: TestClient, history: FakeHistory, route: str
) -> None:
    login_with_portfolio(api, "ana@example.com")
    ana = api.get("/portfolios", headers=WEB).json()[0]["id"]
    login_with_portfolio(api, "bia@example.com")

    stolen = {**WEB, "x-carteira-portfolio": ana}
    response = api.get(f"/portfolio/{route}?quotes=true", headers=stolen)

    assert response.status_code == 404
    assert history.asked == []


@pytest.mark.parametrize("route", ["price-ranges", "price-trends"])
def test_an_unknown_currency_is_refused(api: TestClient, history: FakeHistory, route: str) -> None:
    login_with_portfolio(api)

    response = api.get(f"/portfolio/{route}?currency=EUR&quotes=true", headers=WEB)

    assert response.status_code == 422
    assert history.asked == []


def test_the_request_has_a_cap_on_the_number_of_assets(
    api: TestClient, history: FakeHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import price_ranges  # noqa: PLC0415

    monkeypatch.setattr(price_ranges, "MAX_RANGE_TICKERS", 1)
    login_with_portfolio(api)

    response = api.get("/portfolio/price-ranges?currency=BRL&quotes=true", headers=WEB)

    assert response.status_code == 422
    assert "até 1 ativos" in response.json()["detail"]
    assert history.asked == []


@pytest.mark.parametrize("route", ["price-ranges", "price-trends"])
@pytest.mark.parametrize(("per_user", "expected"), [(True, 429), (False, 503)])
def test_a_busy_gate_answers_429_for_the_person_and_503_for_the_server(
    api: TestClient, history: FakeHistory, per_user: bool, expected: int, route: str
) -> None:
    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=per_user)

    login_with_portfolio(api)
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_price_ranges_gate] = Busy
    try:
        response = api.get(f"/portfolio/{route}?quotes=true", headers=WEB)
    finally:
        overrides.pop(get_price_ranges_gate, None)

    assert response.status_code == expected
    assert history.asked == []


def test_the_range_has_its_own_gate_apart_from_the_value_series() -> None:
    # Duas telas vizinhas (evolução e oportunidades) não disputam a mesma vaga (429/503).
    assert get_price_ranges_gate() is not get_series_gate()


@pytest.mark.parametrize("route", ["price-ranges", "price-trends"])
def test_a_calculation_that_cannot_be_made_is_a_422_without_details(
    api: TestClient, history: FakeHistory, monkeypatch: pytest.MonkeyPatch, route: str
) -> None:
    from carteira.api.routes import price_ranges as routes  # noqa: PLC0415
    from carteira.application import price_ranges  # noqa: PLC0415

    def broken(*_args: object, **_kwargs: object) -> list[object]:
        raise ArithmeticError("detalhe interno")

    monkeypatch.setattr(price_ranges, "load_price_ranges", broken)
    monkeypatch.setattr(routes, "load_price_trends", broken)
    login_with_portfolio(api)

    response = api.get(f"/portfolio/{route}?quotes=true", headers=WEB)

    assert response.status_code == 422
    assert "detalhe interno" not in response.text


def test_an_asset_the_provider_cannot_find_is_left_out(
    api: TestClient, history: FakeHistory, monkeypatch: pytest.MonkeyPatch
) -> None:
    login_with_portfolio(api)
    watch(api, "XXXX3")
    original = history.daily_closes

    def without_xxxx(
        requests: Mapping[str, tuple[Currency, date, date]],
    ) -> dict[str, dict[date, Decimal] | None]:
        found = original(requests)
        found["XXXX3"] = None
        return found

    monkeypatch.setattr(history, "daily_closes", without_xxxx)

    assert tickers(ranges(api)) == ["ITSA4", "MXRF11"]


def trends(api: TestClient, query: str = "currency=BRL&quotes=true") -> dict[str, object]:
    response = api.get(f"/portfolio/price-trends?{query}", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def test_trends_bring_the_changes_and_points_of_the_open_assets(
    api: TestClient, history: FakeHistory
) -> None:
    login_with_portfolio(api)
    watch(api, "TAEE11")

    body = trends(api)

    assert tickers(body) == ["ITSA4", "MXRF11"]  # a lista de acompanhamento não entra
    itsa = body["items"][0]  # type: ignore[index]
    assert [c["days"] for c in itsa["changes"]] == [7, 30, 60, 90, 365]
    assert {c["change_pct"] for c in itsa["changes"]} == {"0.00"}
    assert len(itsa["points"]) == 30
    assert itsa["points"][-1] == {"date": "2026-04-01", "close": "11"}


def test_ranges_bring_the_small_chart_of_open_and_watched_assets(
    api: TestClient, history: FakeHistory
) -> None:
    login_with_portfolio(api)
    watch(api, "TAEE11")

    body = ranges(api)

    assert tickers(body) == ["ITSA4", "MXRF11", "TAEE11"]
    for item in body["items"]:  # type: ignore[attr-defined]
        assert {w["change_pct"] for w in item["windows"]} == {"0.00"}
        # 90 dias inteiros e, antes deles, um a cada três pregões.
        assert len(item["points"]) == 90 + 92
        assert item["points"][-1]["date"] == "2026-04-01"
    assert len(history.asked) == 1  # os mesmos fechamentos da faixa


def test_trends_without_quotes_touch_nothing(api: TestClient, history: FakeHistory) -> None:
    login_with_portfolio(api)

    assert trends(api, "currency=BRL")["items"] == []
    assert history.asked == []


def test_trends_need_login_the_web_header_and_a_known_period(
    api: TestClient, history: FakeHistory
) -> None:
    assert api.get("/portfolio/price-trends?quotes=true", headers=WEB).status_code == 401
    login_with_portfolio(api)

    assert api.get("/portfolio/price-trends?quotes=true").status_code == 403
    assert api.get("/portfolio/price-trends?days=45", headers=WEB).status_code == 422


def test_trends_never_show_the_assets_of_another_user(
    api: TestClient, history: FakeHistory
) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert trends(api)["items"] == []
    assert history.asked == []


@pytest.mark.parametrize(("days", "points"), [(90, 45), (365, 53)])
def test_trends_accept_the_longer_periods_with_a_thinned_chart(
    api: TestClient, history: FakeHistory, days: int, points: int
) -> None:
    login_with_portfolio(api)

    body = trends(api, f"currency=BRL&days={days}&quotes=true")

    assert body["days"] == days
    assert len(body["items"][0]["points"]) == points  # type: ignore[index]
