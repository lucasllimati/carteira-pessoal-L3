"""Visão consolidada da família (ADR 0021): soma só o que foi compartilhado, com auditoria.

Banco real, cotação falsa. Isolamento: sem acesso = 404 ao escolher a carteira; acesso
tirado sai da soma (até no meio do pedido); o que não foi compartilhado nunca entra.
"""

import uuid
from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.adapters.persistence.repositories import MAIN_PORTFOLIO_NAME
from carteira.api.deps import today
from carteira.api.routes.portfolio import get_quote_provider
from carteira.application import family as family_cases
from carteira.application import shares as share_cases
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
OWNER = "ana@example.com"
VIEWER = "bia@example.com"
STRANGER = "caio@example.com"


def csv(ticker: str, quantity: int, price: str) -> bytes:
    return "\n".join(
        [
            "data;ticker;operacao;quantidade;preco;custos;moeda",
            f"10/01/2026;{ticker};compra;{quantity};{price};0;BRL",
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
                price=Money(Decimal("20.00"), Currency.BRL),
                day_change_pct=None,
                as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
            )
            for ticker in tickers
        }


@pytest.fixture
def quotes(api: TestClient) -> Iterator[FakeQuotes]:
    fake = FakeQuotes()
    app: Any = api.app
    app.dependency_overrides[today] = lambda: date(2026, 4, 2)
    app.dependency_overrides[get_quote_provider] = lambda: fake
    yield fake
    app.dependency_overrides.pop(today, None)
    app.dependency_overrides.pop(get_quote_provider, None)


def register(api: TestClient, email: str, file: bytes | None = None) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201, response.text
    if file is not None:
        imported = api.post("/imports", files={"file": ("c.csv", file, "text/csv")}, headers=WEB)
        assert imported.status_code == 201, imported.text


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/login", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 200, response.text


def grant(api: TestClient, portfolio_id: str, *, allow_quotes: bool = False) -> str:
    body = {
        "portfolio_id": portfolio_id,
        "email": VIEWER,
        "allow_quotes": allow_quotes,
        "password": PASSWORD,
    }
    response = api.post("/shares", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def family(api: TestClient, *shares: str, quotes: bool = False) -> tuple[int, dict[str, Any]]:
    params: list[tuple[str, str]] = [("share", s) for s in shares]
    if quotes:
        params.append(("quotes", "true"))
    response = api.get("/family/overview", params=params, headers=WEB)
    return response.status_code, response.json()


def setup_family(api: TestClient, *, allow_quotes: bool = False) -> str:
    """Quem vê tem ITSA4 (R$ 100); a dona tem a principal (PETR4, R$ 1.000) compartilhada e
    uma segunda carteira (VALE3, R$ 5.000) que **não** é compartilhada."""
    register(api, VIEWER, csv("ITSA4", 10, "10,00"))
    register(api, STRANGER)
    register(api, OWNER, csv("PETR4", 100, "10,00"))
    portfolios = api.get("/portfolios", headers=WEB).json()
    main = str(portfolios[0]["id"])
    other = api.post("/portfolios", json={"name": "Particular"}, headers=WEB)
    assert other.status_code == 201, other.text
    hidden = {**WEB, "x-carteira-portfolio": str(other.json()["id"])}
    imported = api.post(
        "/imports",
        files={"file": ("v.csv", csv("VALE3", 100, "50,00"), "text/csv")},
        headers=hidden,
    )
    assert imported.status_code == 201, imported.text
    return grant(api, main, allow_quotes=allow_quotes)


def totals(body: dict[str, Any]) -> list[tuple[bool, str | None, list[tuple[str, str, str]]]]:
    return [
        (
            person["is_self"],
            person["email"],
            [(c["currency"], c["asset_class"], c["current_value"]) for c in person["classes"]],
        )
        for person in body["people"]
    ]


def activity(api: TestClient) -> list[dict[str, Any]]:
    return list(api.get("/account/activity", headers=WEB).json())


def test_overview_sums_self_and_the_shared_portfolio_and_audits_the_owner(
    api: TestClient, quotes: FakeQuotes
) -> None:
    share = setup_family(api)
    sign_in(api, VIEWER)

    status, body = family(api)

    assert status == 200, body
    assert totals(body) == [
        (True, None, [("BRL", "acoes", "100.00")]),
        (False, OWNER, [("BRL", "acoes", "1000.00")]),
    ]
    assert body["people"][1]["portfolios"] == [
        {"name": MAIN_PORTFOLIO_NAME, "share_id": share, "quotes_used": False}
    ]
    assert body["skipped"] == []
    text = str(body)
    assert "PETR4" not in text
    assert "VALE3" not in text
    assert "5000" not in text
    sign_in(api, OWNER)
    visits = [a["detail"] for a in activity(api) if a["action"] == "share.viewed"]
    assert len(visits) == 1
    assert "visão consolidada" in visits[0]


def test_overview_responds_no_store_and_requires_login(api: TestClient, quotes: FakeQuotes) -> None:
    setup_family(api)
    sign_in(api, VIEWER)

    response = api.get("/family/overview", headers=WEB)
    api.cookies.clear()
    anonymous = api.get("/family/overview", headers=WEB)

    assert response.headers["cache-control"] == "no-store"
    assert anonymous.status_code == 401


def test_without_any_share_only_the_person_is_summed_and_picking_one_is_404(
    api: TestClient, quotes: FakeQuotes
) -> None:
    setup_family(api)
    sign_in(api, STRANGER)

    status, body = family(api)
    picked, _ = family(api, str(uuid.uuid4()))

    assert status == 200
    assert totals(body) == [(True, None, [])]
    assert picked == 404


def test_a_stranger_cannot_pick_someone_elses_share(api: TestClient, quotes: FakeQuotes) -> None:
    share = setup_family(api)
    sign_in(api, STRANGER)

    status, body = family(api, share)

    assert status == 404
    assert "1000" not in str(body)
    sign_in(api, OWNER)
    assert not [a for a in activity(api) if a["action"] == "share.viewed"]


def test_the_owner_cannot_sum_her_own_given_share_as_received(
    api: TestClient, quotes: FakeQuotes
) -> None:
    share = setup_family(api)

    status, _ = family(api, share)

    assert status == 404


def test_a_revoked_share_leaves_the_sum_at_once(api: TestClient, quotes: FakeQuotes) -> None:
    share = setup_family(api)
    assert api.delete(f"/shares/{share}", headers=WEB).status_code == 204
    sign_in(api, VIEWER)

    status, body = family(api)
    picked, _ = family(api, share)

    assert status == 200
    assert totals(body) == [(True, None, [("BRL", "acoes", "100.00")])]
    assert picked == 404


def test_a_share_revoked_between_the_audit_and_the_read_is_left_out(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_family(api)
    sign_in(api, VIEWER)
    original = family_cases.open_for_family

    def revoke_right_after(
        repos: share_cases.Repositories, viewer_id: uuid.UUID, wanted: Any, now: datetime
    ) -> family_cases.Opened:
        opened = original(repos, viewer_id, wanted, now)
        for share_id in opened.share_ids:
            row = repos.shares.involving(viewer_id, share_id)
            assert row is not None
            repos.shares.delete(row)
        return opened

    monkeypatch.setattr(family_cases, "open_for_family", revoke_right_after)

    status, body = family(api)

    assert status == 200
    assert totals(body) == [(True, None, [("BRL", "acoes", "100.00")])]


def test_quotes_are_asked_only_for_tickers_whose_owner_allowed(
    api: TestClient, quotes: FakeQuotes
) -> None:
    setup_family(api, allow_quotes=False)
    sign_in(api, VIEWER)

    status, body = family(api, quotes=True)

    assert status == 200
    assert quotes.requested == {"ITSA4": Currency.BRL}
    assert totals(body) == [
        (True, None, [("BRL", "acoes", "200.00")]),
        (False, OWNER, [("BRL", "acoes", "1000.00")]),
    ]


def test_quotes_allowed_by_the_owner_value_her_positions(
    api: TestClient, quotes: FakeQuotes
) -> None:
    setup_family(api, allow_quotes=True)
    sign_in(api, VIEWER)

    _, body = family(api, quotes=True)

    assert set(quotes.requested) == {"ITSA4", "PETR4"}
    assert totals(body)[1] == (False, OWNER, [("BRL", "acoes", "2000.00")])
    assert body["people"][1]["portfolios"][0]["quotes_used"] is True


def test_a_share_over_the_daily_cap_is_skipped_not_summed(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    share = setup_family(api)
    monkeypatch.setattr(share_cases, "MAX_VIEWS_PER_SHARE", 1)
    sign_in(api, VIEWER)
    family(api)

    status, body = family(api)

    assert status == 200
    assert [p["is_self"] for p in body["people"]] == [True]
    assert [s["share_id"] for s in body["skipped"]] == [share]


def test_picking_too_many_shares_is_rejected(api: TestClient, quotes: FakeQuotes) -> None:
    register(api, VIEWER)

    status, _ = family(api, *(str(uuid.uuid4()) for _ in range(21)))

    assert status == 422


def test_overview_requires_the_web_client_header(api: TestClient, quotes: FakeQuotes) -> None:
    setup_family(api)
    sign_in(api, VIEWER)

    assert api.get("/family/overview").status_code == 403


def test_without_quotes_the_provider_is_never_asked(api: TestClient, quotes: FakeQuotes) -> None:
    setup_family(api, allow_quotes=True)
    sign_in(api, VIEWER)

    status, _ = family(api)

    assert status == 200
    assert quotes.requested == {}


def test_the_daily_cap_per_share_counts_both_screens(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    share = setup_family(api)
    monkeypatch.setattr(share_cases, "MAX_VIEWS_PER_SHARE", 1)
    sign_in(api, VIEWER)
    assert api.get(f"/shared/{share}", headers=WEB).status_code == 200

    status, body = family(api)

    assert status == 200
    assert [s["share_id"] for s in body["skipped"]] == [share]


def test_a_person_has_a_daily_cap_of_sums(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_family(api)
    monkeypatch.setattr(family_cases, "MAX_FAMILY_SUMS_PER_DAY", 1)
    sign_in(api, VIEWER)
    assert family(api)[0] == 200

    status, _ = family(api)

    assert status == 429
    sign_in(api, OWNER)
    assert len([a for a in activity(api) if a["action"] == "share.viewed"]) == 1
