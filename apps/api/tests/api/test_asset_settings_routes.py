"""Preço teto, resultado com proventos, metas por ativo e plano em dois níveis (banco real)."""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.routes.portfolio import get_quote_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
        "12/01/2026;BBAS3;compra;20;25,00;0;BRL",
        "14/01/2026;MXRF11;compra;100;10,00;0;BRL",
        "20/03/2026;VOO;compra;1;500,00;0;USD",
    ]
).encode()


class FakeQuotes:
    """ITSA4 a 12 (abaixo do teto de 15), BBAS3 a 30 (acima do teto de 28)."""

    def __init__(self) -> None:
        self.requested: dict[str, Currency] = {}

    def get_quotes(self, tickers: dict[str, Currency]) -> dict[str, Quote]:
        self.requested = dict(tickers)
        prices = {"ITSA4": ("12.00", "0.5"), "BBAS3": ("30.00", None)}
        return {
            ticker: Quote(
                ticker=ticker,
                price=Money(Decimal(price), Currency.BRL),
                day_change_pct=None if change is None else Decimal(change),
                as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
            )
            for ticker, (price, change) in prices.items()
            if ticker in tickers
        }


@pytest.fixture
def quotes(api: TestClient) -> Iterator[FakeQuotes]:
    fake = FakeQuotes()
    api.app.dependency_overrides[today] = lambda: date(2026, 4, 2)  # type: ignore[attr-defined]
    api.app.dependency_overrides[get_quote_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]
    api.app.dependency_overrides.pop(get_quote_provider, None)  # type: ignore[attr-defined]


def login_with_portfolio(api: TestClient, email: str = "ana@example.com") -> str:
    """Cria a conta, importa a carteira e devolve o id da importação."""
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text
    return str(imported.json()["import_id"])


def add_income(api: TestClient, **fields: str) -> None:
    body = {"ticker": "ITSA4", "kind": "dividendo", **fields}
    assert api.post("/income", json=body, headers=WEB).status_code == 201


def positions(api: TestClient, *, with_quotes: bool = True) -> dict[str, dict[str, object]]:
    url = "/portfolio?quotes=true" if with_quotes else "/portfolio"
    data = api.get(url, headers=WEB).json()
    return {p["ticker"]: p for p in data["positions"]}


def set_acoes_targets(api: TestClient, targets: dict[str, str]) -> int:
    body = {"currency": "BRL", "asset_class": "acoes", "targets": targets}
    return api.put("/allocation/tickers", json=body, headers=WEB).status_code


def test_ceiling_is_saved_in_the_asset_currency_and_shows_the_gap(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)

    saved = api.put("/assets/itsa4/ceiling", json={"price": "15"}, headers=WEB)
    api.put("/assets/BBAS3/ceiling", json={"price": "28"}, headers=WEB)

    assert saved.status_code == 200
    assert saved.json() == {"ticker": "ITSA4", "ceiling_price": "15", "currency": "BRL"}
    rows = positions(api)
    assert (rows["ITSA4"]["ceiling_price"], rows["ITSA4"]["ceiling_gap_pct"]) == ("15", "20.00")
    assert rows["BBAS3"]["ceiling_gap_pct"] == "-7.14"
    assert positions(api, with_quotes=False)["ITSA4"]["ceiling_gap_pct"] is None


def test_ceiling_can_be_removed_and_needs_a_traded_asset_and_a_valid_price(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    api.put("/assets/ITSA4/ceiling", json={"price": "15"}, headers=WEB)

    assert api.delete("/assets/ITSA4/ceiling", headers=WEB).status_code == 204
    assert positions(api)["ITSA4"]["ceiling_price"] is None
    assert api.put("/assets/PETR4/ceiling", json={"price": "30"}, headers=WEB).status_code == 404
    assert api.delete("/assets/PETR4/ceiling", headers=WEB).status_code == 404
    for price in ("0", "-1", "1.123456789", "NaN", "1E+15", "1000000000000"):
        response = api.put("/assets/ITSA4/ceiling", json={"price": price}, headers=WEB)
        assert response.status_code == 422, price


def test_position_shows_income_result_with_income_day_change_and_bazin(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    add_income(api, pay_date="2026-03-01", amount="30.00", quantity="100")
    add_income(api, pay_date="2026-02-01", amount="20.00", kind="jcp")
    add_income(api, pay_date="2026-02-10", amount="10.00", kind="outro")

    itsa = positions(api)["ITSA4"]

    assert itsa["income_received"] == "60.00"
    assert (itsa["total_return"], itsa["total_return_pct"]) == ("260.00", "26.00")
    assert itsa["day_change"] == "5.97"  # 1.200 x 0,5 / 100,5
    assert itsa["bazin_ceiling"] == "8.33"  # (0,30 + 0,20) / 6%; "outro" fica de fora
    assert itsa["recurring_per_share"] == "0.5"
    assert isinstance(itsa["months_held"], int)
    assert positions(api)["MXRF11"]["total_return"] is None  # sem cotação


def test_income_paid_after_today_is_not_received_yet(api: TestClient, quotes: FakeQuotes) -> None:
    login_with_portfolio(api)
    add_income(api, pay_date="2026-03-01", amount="30.00", quantity="100")
    add_income(api, pay_date="2026-05-01", amount="40.00", quantity="100")  # hoje é 02/04

    data = api.get("/portfolio?quotes=true", headers=WEB).json()

    itsa = {p["ticker"]: p for p in data["positions"]}["ITSA4"]
    assert (itsa["income_received"], itsa["total_return"]) == ("30.00", "230.00")
    assert data["summary"][0]["income_received"] == "30.00"


def test_summary_adds_income_to_the_result_of_quoted_positions(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    add_income(api, pay_date="2026-03-01", amount="60.00")

    brl = next(s for s in api.get("/portfolio?quotes=true", headers=WEB).json()["summary"])

    assert brl["income_received"] == "60.00"
    # ITSA4 (1.200 - 1.000 + 60) + BBAS3 (600 - 500); MXRF11 sem cotação fica de fora.
    assert (brl["total_return"], brl["total_return_pct"]) == ("360.00", "24.00")


def test_ticker_targets_show_the_weight_inside_the_class_and_the_gap(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)

    assert set_acoes_targets(api, {"itsa4": "60", "BBAS3": "40"}) == 204

    data = api.get("/portfolio?quotes=true", headers=WEB).json()
    rows = {p["ticker"]: p for p in data["positions"]}
    assert (rows["ITSA4"]["class_weight_pct"], rows["ITSA4"]["target_gap"]) == ("66.67", "-120.00")
    assert (rows["BBAS3"]["target_pct"], rows["BBAS3"]["target_gap"]) == ("40.00", "120.00")
    assert rows["MXRF11"]["class_weight_pct"] == "100.00"
    assert rows["MXRF11"]["target_pct"] is None
    assert data["ticker_targets"] == [
        {
            "currency": "BRL",
            "asset_class": "acoes",
            "custom_class": None,
            "ticker": ticker,
            "target_pct": pct,
        }
        for ticker, pct in (("BBAS3", "40.00"), ("ITSA4", "60.00"))
    ]


def test_class_gap_says_how_much_is_missing_for_the_class_target(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    body = {"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}}
    api.put("/allocation/targets", json=body, headers=WEB)

    data = api.get("/portfolio", headers=WEB).json()

    gaps = {c["asset_class"]: c["target_gap"] for c in data["classes"] if c["currency"] == "BRL"}
    assert gaps == {"acoes": "-250.00", "fiis": "250.00"}  # 1.500 e 1.000 de 2.500


@pytest.mark.parametrize(
    ("targets", "message"),
    [
        ({"ITSA4": "60", "BBAS3": "30"}, "100%"),
        ({"ITSA4": "50", "MXRF11": "50"}, "MXRF11 está em FIIs"),
        ({"ITSA4": "50", "PETR4": "50"}, "PETR4 não está na sua carteira"),
        ({"ITSA4": "50", "itsa4": "50"}, "duas vezes"),
    ],
)
def test_invalid_ticker_targets_are_rejected(
    api: TestClient, quotes: FakeQuotes, targets: dict[str, str], message: str
) -> None:
    login_with_portfolio(api)
    body = {"currency": "BRL", "asset_class": "acoes", "targets": targets}

    response = api.put("/allocation/tickers", json=body, headers=WEB)

    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_ticker_targets_need_a_class_of_the_currency(api: TestClient, quotes: FakeQuotes) -> None:
    login_with_portfolio(api)
    body = {"currency": "BRL", "asset_class": "stocks", "targets": {"ITSA4": "100"}}

    assert api.put("/allocation/tickers", json=body, headers=WEB).status_code == 422


def test_empty_ticker_targets_clear_the_class(api: TestClient, quotes: FakeQuotes) -> None:
    login_with_portfolio(api)
    set_acoes_targets(api, {"ITSA4": "100"})

    assert set_acoes_targets(api, {}) == 204

    assert api.get("/portfolio", headers=WEB).json()["ticker_targets"] == []


def test_changing_the_class_of_an_asset_drops_its_old_target(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})

    api.put("/assets/BBAS3", json={"asset_class": "etfs"}, headers=WEB)

    data = api.get("/portfolio", headers=WEB).json()
    assert [t["ticker"] for t in data["ticker_targets"]] == ["ITSA4"]
    assert {p["ticker"]: p["target_pct"] for p in data["positions"]}["BBAS3"] is None


def test_plan_splits_the_class_amount_among_its_tickers(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})

    plan = api.post("/allocation/plan", json={"currency": "BRL", "amount": "1000"}, headers=WEB)

    items = {item["asset_class"]: item for item in plan.json()["items"]}
    # Pelo custo: ações 1.500 (ITSA4 1.000, BBAS3 500) e FIIs 1.000; total depois 3.500.
    assert items["acoes"]["amount"] == "250.00"
    assert [(t["ticker"], t["amount"], t["quantity"]) for t in items["acoes"]["tickers"]] == [
        ("BBAS3", "200.00", None),
        ("ITSA4", "50.00", None),
    ]
    assert items["fiis"]["has_ticker_targets"] is False
    assert items["fiis"]["tickers"] == []


def test_plan_puts_the_best_graded_first_without_changing_the_amounts(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})
    graded = api.put("/watchlist/ITSA4", json={"currency": "BRL", "priority": 5}, headers=WEB)
    assert graded.status_code < 300

    plan = api.post("/allocation/plan", json={"currency": "BRL", "amount": "1000"}, headers=WEB)

    items = {item["asset_class"]: item for item in plan.json()["items"]}
    assert [(t["ticker"], t["amount"], t["priority"]) for t in items["acoes"]["tickers"]] == [
        ("ITSA4", "50.00", 5),
        ("BBAS3", "200.00", None),
    ]


def test_plan_leaves_out_tickers_above_the_ceiling_and_suggests_whole_shares(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})
    api.put("/assets/BBAS3/ceiling", json={"price": "28"}, headers=WEB)
    body = {"currency": "BRL", "amount": "1000", "quotes": True}

    plan = api.post("/allocation/plan", json=body, headers=WEB)

    acoes = next(item for item in plan.json()["items"] if item["asset_class"] == "acoes")
    assert acoes["above_ceiling"] == ["BBAS3"]
    assert [(t["ticker"], t["amount"], t["price"], t["quantity"]) for t in acoes["tickers"]] == [
        ("ITSA4", acoes["amount"], "12.00", str(int(Decimal(acoes["amount"]) // 12)))
    ]
    assert set(quotes.requested) == {"ITSA4", "BBAS3", "MXRF11"}  # VOO (dólar) não vai


def test_plan_leaves_out_tickers_with_a_ceiling_and_no_quote(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    body = {"currency": "BRL", "asset_class": "fiis", "targets": {"MXRF11": "100"}}
    api.put("/allocation/tickers", json=body, headers=WEB)
    api.put("/assets/MXRF11/ceiling", json={"price": "11"}, headers=WEB)
    request = {"currency": "BRL", "amount": "1000", "quotes": True}

    plan = api.post("/allocation/plan", json=request, headers=WEB)

    fiis = next(item for item in plan.json()["items"] if item["asset_class"] == "fiis")
    assert (fiis["tickers"], fiis["unpriced"]) == ([], ["MXRF11"])


def test_plan_leaves_out_the_ticker_over_the_asset_limit_and_says_so(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})
    # Pelo custo, em reais: ITSA4 1.000 (40%), BBAS3 500 (20%), MXRF11 1.000 (40%) de 2.500.
    api.put("/allocation/limits", json={"asset_pct": "30"}, headers=WEB)
    body = {"currency": "BRL", "amount": "1000", "quotes": False}

    plan = api.post("/allocation/plan", json=body, headers=WEB)

    assert plan.status_code == 200
    assert plan.json()["asset_limit_pct"] == "30"
    acoes = next(item for item in plan.json()["items"] if item["asset_class"] == "acoes")
    assert acoes["over_asset_limit"] == ["ITSA4"]
    assert [(t["ticker"], t["amount"]) for t in acoes["tickers"]] == [("BBAS3", acoes["amount"])]


def test_plan_without_an_asset_limit_leaves_nobody_out(api: TestClient, quotes: FakeQuotes) -> None:
    login_with_portfolio(api)
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})

    plan = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "1000", "quotes": False}, headers=WEB
    )

    acoes = next(item for item in plan.json()["items"] if item["asset_class"] == "acoes")
    assert plan.json()["asset_limit_pct"] is None
    assert acoes["over_asset_limit"] == []
    assert {t["ticker"] for t in acoes["tickers"]} == {"ITSA4", "BBAS3"}


def test_the_asset_limit_of_one_person_does_not_shape_the_plan_of_another(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/allocation/limits", json={"asset_pct": "1"}, headers=WEB)
    login_with_portfolio(api, "bia@example.com")
    api.put(
        "/allocation/targets",
        json={"currency": "BRL", "targets": {"acoes": "50", "fiis": "50"}},
        headers=WEB,
    )
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})

    plan = api.post(
        "/allocation/plan", json={"currency": "BRL", "amount": "1000", "quotes": False}, headers=WEB
    )

    acoes = next(item for item in plan.json()["items"] if item["asset_class"] == "acoes")
    assert plan.json()["asset_limit_pct"] is None
    assert acoes["over_asset_limit"] == []
    assert {t["ticker"] for t in acoes["tickers"]} == {"ITSA4", "BBAS3"}


def test_undoing_the_import_drops_the_settings_of_assets_that_left(
    api: TestClient, quotes: FakeQuotes
) -> None:
    import_id = login_with_portfolio(api)
    api.put("/assets/ITSA4/ceiling", json={"price": "15"}, headers=WEB)
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})

    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204

    assert api.get("/portfolio", headers=WEB).json()["ticker_targets"] == []
    assert (
        api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
            "asset_settings"
        ]
        == []
    )


def activity(api: TestClient) -> list[tuple[str, str]]:
    return [(a["action"], a["detail"]) for a in api.get("/account/activity", headers=WEB).json()]


def ceilings(api: TestClient) -> dict[str, str | None]:
    rows = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "asset_settings"
    ]
    return {row["ticker"]: row["ceiling_price"] for row in rows}


MANUAL = {
    "trade_date": "2026-02-10",
    "ticker": "VALE3",
    "side": "buy",
    "quantity": "10",
    "unit_price": "60.00",
    "fees": "0",
}


def test_deleting_the_only_trade_of_an_asset_drops_its_settings_and_audits_it(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    trade_id = api.post("/trades", json=MANUAL, headers=WEB).json()["id"]
    api.put("/assets/VALE3/ceiling", json={"price": "70"}, headers=WEB)
    api.put("/assets/ITSA4/ceiling", json={"price": "15"}, headers=WEB)

    assert api.delete(f"/trades/{trade_id}", headers=WEB).status_code == 204

    assert ceilings(api) == {"ITSA4": "15"}
    assert ("asset.settings_dropped", "Preço teto e metas removidos: VALE3") in activity(api)


def test_changing_the_ticker_of_a_trade_drops_the_old_asset_settings(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    trade_id = api.post("/trades", json=MANUAL, headers=WEB).json()["id"]
    api.put("/assets/VALE3/ceiling", json={"price": "70"}, headers=WEB)

    fixed = api.put(f"/trades/{trade_id}", json={**MANUAL, "ticker": "VALE5"}, headers=WEB)

    assert fixed.status_code == 200, fixed.text
    assert "VALE3" not in ceilings(api)


def test_deleting_the_only_event_of_an_asset_drops_its_settings(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api)
    event = {
        "event_date": "2026-02-10",
        "ticker": "XPTO3",
        "kind": "subscription",
        "quantity": "10",
        "unit_cost": "5",
    }
    event_id = api.post("/corporate-events", json=event, headers=WEB).json()["id"]
    api.put("/assets/XPTO3/ceiling", json={"price": "6"}, headers=WEB)
    assert "XPTO3" in ceilings(api)

    assert api.delete(f"/corporate-events/{event_id}", headers=WEB).status_code == 204

    assert "XPTO3" not in ceilings(api)


def test_same_asset_in_two_accounts_keeps_each_ones_settings(
    api: TestClient, quotes: FakeQuotes
) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/assets/ITSA4/ceiling", json={"price": "15"}, headers=WEB)
    set_acoes_targets(api, {"ITSA4": "60", "BBAS3": "40"})
    add_income(api, pay_date="2026-03-01", amount="30.00", quantity="100")
    ana_cookie = api.cookies.get("carteira_session")
    login_with_portfolio(api, "bia@example.com")

    api.put("/assets/ITSA4/ceiling", json={"price": "99"}, headers=WEB)
    set_acoes_targets(api, {"ITSA4": "100"})

    bia = {p["ticker"]: p for p in api.get("/portfolio", headers=WEB).json()["positions"]}
    assert (bia["ITSA4"]["ceiling_price"], bia["ITSA4"]["target_pct"]) == ("99", "100.00")
    assert bia["ITSA4"]["income_received"] == "0.00"
    assert bia["BBAS3"]["target_pct"] is None
    api.cookies.clear()
    api.cookies.set("carteira_session", str(ana_cookie))
    ana = {p["ticker"]: p for p in api.get("/portfolio", headers=WEB).json()["positions"]}
    assert (ana["ITSA4"]["ceiling_price"], ana["ITSA4"]["target_pct"]) == ("15", "60.00")
    assert ana["ITSA4"]["income_received"] == "30.00"


def test_users_never_touch_each_others_asset_settings(api: TestClient, quotes: FakeQuotes) -> None:
    login_with_portfolio(api, "ana@example.com")
    api.put("/assets/ITSA4/ceiling", json={"price": "15"}, headers=WEB)
    set_acoes_targets(api, {"ITSA4": "100"})
    ana_cookie = api.cookies.get("carteira_session")
    api.cookies.clear()
    api.post("/auth/register", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB)

    assert api.put("/assets/ITSA4/ceiling", json={"price": "1"}, headers=WEB).status_code == 404
    assert api.delete("/assets/ITSA4/ceiling", headers=WEB).status_code == 404
    assert set_acoes_targets(api, {"ITSA4": "100"}) == 422
    assert set_acoes_targets(api, {}) == 204  # só apaga as metas da Bia (nenhuma)
    assert api.get("/portfolio", headers=WEB).json()["ticker_targets"] == []

    api.cookies.clear()
    api.cookies.set("carteira_session", str(ana_cookie))
    data = api.get("/portfolio", headers=WEB).json()
    assert {p["ticker"]: p["ceiling_price"] for p in data["positions"]}["ITSA4"] == "15"
    assert [t["ticker"] for t in data["ticker_targets"]] == ["ITSA4"]


def test_asset_settings_routes_require_login_and_the_web_header(api: TestClient) -> None:
    body = {"currency": "BRL", "asset_class": "acoes", "targets": {}}
    assert api.put("/assets/ITSA4/ceiling", json={"price": "1"}, headers=WEB).status_code == 401
    assert api.put("/allocation/tickers", json=body, headers=WEB).status_code == 401
    login_with_portfolio(api)

    assert api.put("/assets/ITSA4/ceiling", json={"price": "1"}).status_code == 403
    assert api.delete("/assets/ITSA4/ceiling").status_code == 403
    assert api.put("/allocation/tickers", json=body).status_code == 403
