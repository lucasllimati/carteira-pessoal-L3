"""Visão da família: acesso só de leitura entre contas (banco real, cotação falsa)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today
from carteira.api.report_gate import ReportBusyError, ReportGate, get_shared_gate
from carteira.api.routes.portfolio import get_quote_provider
from carteira.application import shares as cases
from carteira.application.account import DELETE_CONFIRMATION
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
OWNER = "ana@example.com"
VIEWER = "bia@example.com"
STRANGER = "caio@example.com"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "10/01/2026;ITSA4;compra;100;10,00;0;BRL",
    ]
).encode()


class FakeQuotes:
    def __init__(self) -> None:
        self.requested: dict[str, Currency] = {}

    def get_quotes(self, tickers: dict[str, Currency]) -> dict[str, Quote]:
        self.requested = dict(tickers)
        return {
            ticker: Quote(
                ticker=ticker,
                price=Money(Decimal("12.00"), Currency.BRL),
                day_change_pct=None,
                as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
            )
            for ticker in tickers
        }


@pytest.fixture
def quotes(api: TestClient) -> Iterator[FakeQuotes]:
    fake = FakeQuotes()
    api.app.dependency_overrides[today] = lambda: date(2026, 4, 2)  # type: ignore[attr-defined]
    api.app.dependency_overrides[get_quote_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]
    api.app.dependency_overrides.pop(get_quote_provider, None)  # type: ignore[attr-defined]


def register(api: TestClient, email: str, *, with_file: bool = False) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201, response.text
    if with_file:
        imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
        assert imported.status_code == 201, imported.text


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/login", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 200, response.text


def main_portfolio(api: TestClient) -> str:
    return str(api.get("/portfolios", headers=WEB).json()[0]["id"])


def grant(api: TestClient, email: str = VIEWER, **changes: Any) -> Any:
    body = {
        "portfolio_id": main_portfolio(api),
        "email": email,
        "allow_quotes": False,
        "password": PASSWORD,
    } | changes
    return api.post("/shares", json=body, headers=WEB)


def shared_by_owner(api: TestClient, *, allow_quotes: bool = False) -> str:
    """Cria as três contas, a dona dá acesso a quem vê e a sessão fica na dona."""
    register(api, VIEWER)
    register(api, STRANGER)
    register(api, OWNER, with_file=True)
    created = grant(api, allow_quotes=allow_quotes)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def actions(api: TestClient) -> list[str]:
    return [item["action"] for item in api.get("/account/activity", headers=WEB).json()]


def test_viewer_reads_the_shared_portfolio_and_the_owner_sees_the_visit(
    api: TestClient, quotes: FakeQuotes
) -> None:
    share = shared_by_owner(api)
    sign_in(api, VIEWER)

    response = api.get(f"/shared/{share}", headers=WEB)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["owner_email"] == OWNER
    assert [p["ticker"] for p in body["portfolio"]["positions"]] == ["ITSA4"]
    assert body["income"]["events"] == []
    assert api.get("/portfolio", headers=WEB).json()["positions"] == []
    sign_in(api, OWNER)
    assert "share.viewed" in actions(api)
    assert api.get("/shares", headers=WEB).json()["given"][0]["last_viewed_at"] is not None


def test_a_stranger_gets_404_for_the_view_and_for_removing(
    api: TestClient, quotes: FakeQuotes
) -> None:
    share = shared_by_owner(api)
    sign_in(api, STRANGER)

    assert api.get(f"/shared/{share}", headers=WEB).status_code == 404
    assert api.delete(f"/shares/{share}", headers=WEB).status_code == 404
    assert api.get("/shares", headers=WEB).json() == {"given": [], "received": []}


def test_the_owner_does_not_use_the_viewer_route(api: TestClient, quotes: FakeQuotes) -> None:
    share = shared_by_owner(api)

    assert api.get(f"/shared/{share}", headers=WEB).status_code == 404


def test_viewer_cannot_use_the_shared_portfolio_in_the_normal_routes(
    api: TestClient, quotes: FakeQuotes
) -> None:
    shared_by_owner(api)
    portfolio = main_portfolio(api)
    sign_in(api, VIEWER)
    headers = WEB | {"x-carteira-portfolio": portfolio}

    assert api.get("/portfolio", headers=headers).status_code == 404
    assert api.get("/income", headers=headers).status_code == 404
    assert grant(api, STRANGER, portfolio_id=portfolio).status_code == 404


def test_revoking_ends_the_access(api: TestClient, quotes: FakeQuotes) -> None:
    share = shared_by_owner(api)

    assert api.delete(f"/shares/{share}", headers=WEB).status_code == 204

    assert "share.revoked" in actions(api)
    sign_in(api, VIEWER)
    assert api.get(f"/shared/{share}", headers=WEB).status_code == 404
    assert "share.ended" in actions(api)


def test_the_viewer_can_leave(api: TestClient, quotes: FakeQuotes) -> None:
    share = shared_by_owner(api)
    sign_in(api, VIEWER)

    assert api.delete(f"/shares/{share}", headers=WEB).status_code == 204

    sign_in(api, OWNER)
    assert api.get("/shares", headers=WEB).json()["given"] == []
    assert "share.left" in actions(api)


@pytest.mark.parametrize(("allowed", "sent"), [(False, set()), (True, {"ITSA4"})])
def test_quotes_only_leave_when_the_owner_allowed(
    api: TestClient, quotes: FakeQuotes, allowed: bool, sent: set[str]
) -> None:
    share = shared_by_owner(api, allow_quotes=allowed)
    sign_in(api, VIEWER)

    response = api.get(f"/shared/{share}?quotes=true", headers=WEB)

    assert response.status_code == 200, response.text
    assert set(quotes.requested) == sent
    assert response.json()["portfolio"]["quotes_requested"] is allowed


def test_granting_asks_for_the_password(api: TestClient, quotes: FakeQuotes) -> None:
    register(api, VIEWER)
    register(api, OWNER)

    assert grant(api, password="senha errada demais").status_code == 403
    assert api.get("/shares", headers=WEB).json()["given"] == []


@pytest.mark.parametrize(
    ("email", "expected"),
    [(OWNER, 422), ("ninguem@example.com", 404), ("sem-arroba", 422)],
)
def test_granting_refuses_self_unknown_and_malformed_email(
    api: TestClient, quotes: FakeQuotes, email: str, expected: int
) -> None:
    register(api, OWNER)

    assert grant(api, email).status_code == expected


def test_granting_twice_is_refused(api: TestClient, quotes: FakeQuotes) -> None:
    shared_by_owner(api)

    assert grant(api).status_code == 422


def test_granting_stops_at_the_limit(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared_by_owner(api)
    monkeypatch.setattr(cases, "MAX_SHARES", 1)

    assert grant(api, STRANGER).status_code == 422


def test_views_stop_at_the_daily_limit(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    share = shared_by_owner(api)
    monkeypatch.setattr(cases, "MAX_VIEWS_PER_SHARE", 1)
    sign_in(api, VIEWER)

    assert api.get(f"/shared/{share}", headers=WEB).status_code == 200
    assert api.get(f"/shared/{share}", headers=WEB).status_code == 429


class BusyGate(ReportGate):
    """Como se a pessoa já tivesse uma abertura em andamento."""

    @contextmanager
    def slot(self, user_id: uuid.UUID) -> Iterator[None]:
        raise ReportBusyError(per_user=True)
        yield


def test_a_second_view_in_parallel_is_refused(api: TestClient, quotes: FakeQuotes) -> None:
    share = shared_by_owner(api)
    sign_in(api, VIEWER)
    api.app.dependency_overrides[get_shared_gate] = BusyGate  # type: ignore[attr-defined]

    response = api.get(f"/shared/{share}", headers=WEB)

    api.app.dependency_overrides.pop(get_shared_gate, None)  # type: ignore[attr-defined]
    assert response.status_code == 429


@pytest.mark.parametrize("path", ["/shares", "/shared/00000000-0000-4000-8000-000000000000"])
def test_routes_need_login_and_the_web_header(api: TestClient, path: str) -> None:
    api.cookies.clear()

    assert api.get(path, headers=WEB).status_code == 401
    register(api, OWNER)
    assert api.get(path).status_code == 403


def test_deleting_the_viewer_account_removes_the_access(
    api: TestClient, quotes: FakeQuotes
) -> None:
    shared_by_owner(api)
    sign_in(api, VIEWER)
    gone = api.post(
        "/account/delete",
        json={"password": PASSWORD, "confirmation": DELETE_CONFIRMATION},
        headers=WEB,
    )
    assert gone.status_code == 204, gone.text

    sign_in(api, OWNER)
    assert api.get("/shares", headers=WEB).json()["given"] == []


def test_export_lists_both_sides(api: TestClient, quotes: FakeQuotes) -> None:
    shared_by_owner(api)

    given = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    sign_in(api, VIEWER)
    received = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert given["version"] == 56
    assert [s["viewer_email"] for s in given["shares_given"]] == [VIEWER]
    assert [s["owner_email"] for s in received["shares_received"]] == [OWNER]
    assert received["trades"] == []


def test_the_view_only_shows_the_shared_portfolio_and_the_declared_fields(
    api: TestClient, quotes: FakeQuotes
) -> None:
    share = shared_by_owner(api)
    other = api.post("/portfolios", json={"name": "Reservada"}, headers=WEB).json()["id"]
    imported = api.post(
        "/imports",
        files={"file": ("o.csv", CSV.replace(b"ITSA4", b"BBAS3"), "text/csv")},
        headers=WEB | {"x-carteira-portfolio": other},
    )
    assert imported.status_code == 201, imported.text
    sale = CSV.replace(b"10/01/2026", b"20/01/2026").replace(b"compra;100", b"venda;10")
    sold = api.post("/imports", files={"file": ("v.csv", sale, "text/csv")}, headers=WEB)
    assert sold.status_code == 201, sold.text
    trade = {
        "trade_date": "2026-02-02",
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "1",
        "unit_price": "10",
        "institution": "Corretora Reservada",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201
    paid = {"pay_date": "2026-02-10", "ticker": "ITSA4", "kind": "dividendo", "amount": "3.21"}
    assert api.post("/income", json=paid, headers=WEB).status_code == 201
    sign_in(api, VIEWER)

    response = api.get(f"/shared/{share}", headers=WEB)

    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert "BBAS3" not in response.text
    assert set(body["portfolio"]) == {"quotes_requested", "summary", "positions", "holdings"}
    assert "realized_profit" not in body["portfolio"]["summary"][0]
    assert set(body["portfolio"]["positions"][0]) == {
        "ticker",
        "name",
        "asset_class",
        "currency",
        "quantity",
        "average_cost",
        "total_cost",
        "market_price",
        "market_value",
        "weight_pct",
        "income_received",
        "quote_as_of",
    }
    assert "Corretora Reservada" not in response.text
    assert set(body["income"]) == {"summary", "months", "events"}
    assert set(body["income"]["summary"][0]) == {
        "currency",
        "total",
        "last_12_months",
        "monthly_average",
        "average_months",
        "estimated_12_months",
    }


@pytest.mark.parametrize("gone", ["portfolio", "account"])
def test_deleting_what_is_shared_ends_the_access(
    api: TestClient, quotes: FakeQuotes, gone: str
) -> None:
    register(api, VIEWER)
    register(api, OWNER)
    extra = api.post("/portfolios", json={"name": "Extra"}, headers=WEB).json()["id"]
    share = grant(api, portfolio_id=extra).json()["id"]
    if gone == "portfolio":
        done = api.request(
            "DELETE", f"/portfolios/{extra}", json={"password": PASSWORD}, headers=WEB
        )
    else:
        body = {"password": PASSWORD, "confirmation": DELETE_CONFIRMATION}
        done = api.post("/account/delete", json=body, headers=WEB)
    assert done.status_code == 204, done.text
    sign_in(api, VIEWER)

    assert api.get(f"/shared/{share}", headers=WEB).status_code == 404


def test_guessing_emails_is_limited_even_with_successes_in_between(
    api: TestClient, quotes: FakeQuotes
) -> None:
    register(api, VIEWER)
    register(api, OWNER)

    codes = [grant(api, f"ninguem{n}@example.com").status_code for n in range(4)]
    codes.append(grant(api).status_code)
    codes.append(grant(api, "outro@example.com").status_code)

    assert codes == [404, 404, 404, 404, 201, 429]


def test_granting_stops_at_the_daily_limit(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    share = shared_by_owner(api)
    monkeypatch.setattr(cases, "MAX_GRANTS_PER_DAY", 1)
    assert api.delete(f"/shares/{share}", headers=WEB).status_code == 204

    assert grant(api).status_code == 422
