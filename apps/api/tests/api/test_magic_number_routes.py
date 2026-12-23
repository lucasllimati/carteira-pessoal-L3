"""Número mágico e metas por ativo (banco real, cotação falsa)."""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import AssetGoalRepository, UserRepository
from carteira.api.deps import today
from carteira.api.report_gate import ReportGate, get_magic_gate
from carteira.api.routes.portfolio import get_quote_provider
from carteira.application import magic_number as cases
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
        "14/02/2026;MXRF11;compra;100;10,00;0;BRL",
        "20/03/2026;VOO;compra;1;500,00;0;USD",
    ]
).encode()


class FakeQuotes:
    def __init__(self) -> None:
        self.requested: dict[str, Currency] = {}

    def get_quotes(self, tickers: dict[str, Currency]) -> dict[str, Quote]:
        self.requested = dict(tickers)
        prices = {"ITSA4": "12.00", "BBAS3": "30.00"}
        return {
            ticker: Quote(
                ticker=ticker,
                price=Money(Decimal(price), Currency.BRL),
                day_change_pct=None,
                as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
            )
            for ticker, price in prices.items()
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


def sign_up(api: TestClient, email: str = "ana@example.com", *, with_file: bool = True) -> str:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    if not with_file:
        return ""
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code == 201, imported.text
    return str(imported.json()["import_id"])


def add_income(api: TestClient, ticker: str, day: str, amount: str) -> None:
    body = {
        "ticker": ticker,
        "kind": "dividendo",
        "pay_date": day,
        "amount": amount,
        "quantity": "100",
    }
    assert api.post("/income", json=body, headers=WEB).status_code == 201


def report(api: TestClient, *, with_quotes: bool = True, **headers: str) -> dict[str, Any]:
    url = "/portfolio/magic-number" + ("?quotes=true" if with_quotes else "")
    response = api.get(url, headers={**WEB, **headers})
    assert response.status_code == 200, response.text
    return dict(response.json())


def assets(api: TestClient, **options: Any) -> dict[str, dict[str, Any]]:
    return {a["ticker"]: a for a in report(api, **options)["assets"]}


def set_goals(
    api: TestClient, tickers: list[str], steps: list[str], kind: str = "value", **headers: str
) -> int:
    body = {"tickers": tickers, "kind": kind, "steps": steps}
    return api.put("/portfolio/asset-goals", json=body, headers={**WEB, **headers}).status_code


def test_the_magic_number_uses_the_year_average_by_default(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)
    for day in ("2026-01-15", "2026-02-15", "2026-03-15"):
        add_income(api, "ITSA4", day, "10.00")

    data = report(api)
    itsa = {a["ticker"]: a for a in data["assets"]}["ITSA4"]

    assert (data["month"], data["quotes_requested"]) == ("2026-04", True)
    assert (itsa["quantity"], itsa["price"], itsa["price_source"]) == ("100", "12", "quote")
    assert itsa["bases"]["year_average"] == {
        "income_per_unit": "0.075",
        "magic_number": 160,
        "missing_quantity": "60",
        "missing_cost": "720.00",
        "income": "7.50",
        "progress_pct": "62.50",
        # Ainda no nível 0: o próximo é o próprio número mágico, sem marco redondo à parte.
        "level": 0,
        "next_level": {
            "level": 1,
            "quantity": "160",
            "missing_quantity": "60",
            "missing_cost": "720.00",
            "progress_pct": "62.50",
        },
        "round_level": None,
    }
    assert itsa["bases"]["last_payment"]["magic_number"] == 120
    assert itsa["bases"]["twelve_months"]["magic_number"] == 480
    assert (itsa["months_paid"], itsa["last_paid_on"]) == (3, "2026-03-15")
    assert [
        (m["month"], m["income_per_unit"], m["average_per_unit"], m["magic_number"], m["quantity"])
        for m in itsa["months"]
    ] == [
        ("2026-01", "0.1", "0.1", 120, "100"),
        ("2026-02", "0.1", "0.1", 120, "100"),
        ("2026-03", "0.1", "0.1", 120, "100"),
        ("2026-04", "0", "0.075", 160, "100"),
    ]


def test_levels_show_the_next_step_and_the_next_round_milestone(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)
    add_income(api, "MXRF11", "2026-03-15", "60.00")  # 0,60 por cota no último pagamento

    view = assets(api, with_quotes=False)["MXRF11"]["bases"]["last_payment"]

    # Preço médio 10,00 ÷ 0,60 → 17 cotas; 100 cotas = 5 vezes: compra 5 cotas por pagamento.
    assert (view["magic_number"], view["level"]) == (17, 5)
    assert view["next_level"] == {
        "level": 6,
        "quantity": "102",
        "missing_quantity": "2",
        "missing_cost": "20.00",
        "progress_pct": "98.04",
    }
    assert view["round_level"] == {
        "level": 10,
        "quantity": "170",
        "missing_quantity": "70",
        "missing_cost": "700.00",
        "progress_pct": "58.82",
    }


def test_without_income_there_is_no_level(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)

    assert assets(api)["ITSA4"]["bases"]["year_average"] is None


def test_without_quotes_the_average_price_is_used_and_nothing_leaves(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)
    add_income(api, "ITSA4", "2026-03-15", "10.00")

    rows = assets(api, with_quotes=False)

    assert quotes.requested == {}
    assert (rows["ITSA4"]["price"], rows["ITSA4"]["price_source"]) == ("10", "average_cost")
    assert rows["BBAS3"]["bases"] == {
        "year_average": None,
        "twelve_months": None,
        "last_payment": None,
    }
    assert rows["VOO"]["currency"] == "USD"
    # Antes da compra (fevereiro), o mês aparece sem quantidade.
    assert [m["quantity"] for m in rows["MXRF11"]["months"]] == ["0", "100", "100", "100"]


def test_goals_in_steps_are_set_for_several_assets_and_follow_the_value(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)

    assert set_goals(api, ["itsa4", "MXRF11"], ["1000", "5000"]) == 204

    rows = assets(api)
    assert rows["ITSA4"]["goal"] == {
        "kind": "value",
        "steps": [{"target": "1000", "reached": True}, {"target": "5000", "reached": False}],
        "current": "1200.00",
        "active": "5000",
        "progress_pct": "24.00",
        "missing": "3800.00",
        "missing_quantity": "317",
        "missing_cost": "3800.00",
        "done": False,
    }
    # Sem cotação, o valor aplicado (1.000,00) alcança a primeira etapa.
    assert rows["MXRF11"]["goal"]["missing_quantity"] == "400"
    assert rows["BBAS3"]["goal"] is None


def test_quantity_goals_are_replaced_and_removed(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)
    set_goals(api, ["ITSA4"], ["150"], "quantity")

    assert set_goals(api, ["ITSA4"], ["200", "300"], "quantity") == 204
    goal = assets(api)["ITSA4"]["goal"]
    assert (goal["current"], goal["active"], goal["missing"], goal["missing_cost"]) == (
        "100",
        "200",
        "100",
        "1200.00",
    )

    assert set_goals(api, ["ITSA4"], [], "quantity") == 204
    assert assets(api)["ITSA4"]["goal"] is None


def test_an_unknown_asset_stops_the_whole_change(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)

    assert set_goals(api, ["ITSA4", "PETR4"], ["10"], "quantity") == 404

    assert assets(api)["ITSA4"]["goal"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"tickers": [], "kind": "quantity", "steps": ["1"]},
        {"tickers": ["ITSA4", "itsa4"], "kind": "quantity", "steps": ["1"]},
        {"tickers": ["ITSA4"], "kind": "percent", "steps": ["1"]},
        {"tickers": ["ITSA4"], "kind": "quantity", "steps": ["10", "5"]},
        {"tickers": ["ITSA4"], "kind": "quantity", "steps": ["0"]},
        {"tickers": ["ITSA4"], "kind": "value", "steps": ["1.001"]},
        {"tickers": ["ITSA4"], "kind": "quantity", "steps": ["NaN"]},
        {"tickers": ["ITSA4"], "kind": "quantity", "steps": [str(n) for n in range(1, 12)]},
        # Um valor em reais e em dólares ao mesmo tempo não quer dizer nada.
        {"tickers": ["ITSA4", "VOO"], "kind": "value", "steps": ["1000"]},
    ],
)
def test_invalid_changes_are_refused(
    api: TestClient, quotes: FakeQuotes, body: dict[str, object]
) -> None:
    sign_up(api)

    response = api.put("/portfolio/asset-goals", json=body, headers=WEB)

    assert response.status_code == 422, response.text


def test_quantity_goals_may_mix_currencies(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)

    assert set_goals(api, ["ITSA4", "VOO"], ["500"], "quantity") == 204


def test_goals_are_private_to_the_person_and_the_portfolio(
    api: TestClient, quotes: FakeQuotes, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    set_goals(api, ["ITSA4"], ["150"], "quantity")
    with session_factory.begin() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        second = str(PortfolioRepository(session).add(user.id, "Carteira 2").id)

    other_portfolio = {"x-carteira-portfolio": second}
    assert report(api, **other_portfolio)["assets"] == []
    assert set_goals(api, ["ITSA4"], [], "quantity", **other_portfolio) == 404

    sign_up(api, "bia@example.com", with_file=False)
    assert report(api)["assets"] == []
    assert set_goals(api, ["ITSA4"], [], "quantity") == 404
    assert set_goals(api, ["ITSA4"], ["1"], "quantity", **other_portfolio) == 404
    assert api.get("/portfolio/magic-number", headers={**WEB, **other_portfolio}).status_code == 404

    api.cookies.clear()
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert assets(api)["ITSA4"]["goal"]["active"] == "150"


def test_the_routes_need_a_session_and_the_web_header(api: TestClient) -> None:
    body = {"tickers": ["ITSA4"], "kind": "quantity", "steps": ["1"]}
    assert api.get("/portfolio/magic-number", headers=WEB).status_code == 401
    assert api.put("/portfolio/asset-goals", json=body, headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/portfolio/magic-number").status_code == 403
    assert api.put("/portfolio/asset-goals", json=body).status_code == 403


def test_goals_leave_with_the_import_and_appear_in_the_export_and_activity(
    api: TestClient, quotes: FakeQuotes
) -> None:
    import_id = sign_up(api)
    set_goals(api, ["ITSA4"], ["150", "300"], "quantity")

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert [(g["ticker"], g["kind"], g["target"]) for g in exported["asset_goals"]] == [
        ("ITSA4", "quantity", "150"),
        ("ITSA4", "quantity", "300"),
    ]
    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204
    after = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert after["asset_goals"] == []
    actions = {a["action"]: a["detail"] for a in after["activity"]}
    assert actions["asset.goals_set"] == "Meta por ativo definida: ITSA4"
    assert actions["asset.goals_dropped"] == "Metas removidas: ITSA4"


def test_a_second_report_while_one_is_running_is_refused(api: TestClient) -> None:
    sign_up(api, with_file=False)

    class Busy(ReportGate):
        def __init__(self) -> None:
            super().__init__(total=1, wait_seconds=0)

    gate = Busy()
    api.app.dependency_overrides[get_magic_gate] = lambda: gate  # type: ignore[attr-defined]
    user = uuid.UUID(int=0)
    with gate.slot(user):  # a única vaga do processo está ocupada
        response = api.get("/portfolio/magic-number", headers=WEB)
    api.app.dependency_overrides.pop(get_magic_gate)  # type: ignore[attr-defined]

    assert response.status_code == 503


def test_a_report_with_too_many_assets_is_refused(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    monkeypatch.setattr(cases, "MAX_REPORT_ASSETS", 3)

    response = api.get("/portfolio/magic-number", headers=WEB)

    assert response.status_code == 422
    assert "3 ativos" in response.json()["detail"]


def test_a_goal_left_on_a_code_out_of_the_history_can_still_be_removed(
    api: TestClient, quotes: FakeQuotes, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    with session_factory.begin() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        main = PortfolioRepository(session).main(user.id).id
        AssetGoalRepository(session, main).replace(
            user.id, "SOBRA3", currency="BRL", kind="quantity", steps=[Decimal(10)]
        )

    assert set_goals(api, ["SOBRA3"], ["20"], "quantity") == 404
    assert set_goals(api, ["SOBRA3"], [], "quantity") == 204
    assert "SOBRA3" not in assets(api)
    assert set_goals(api, ["SOBRA3"], [], "quantity") == 404
