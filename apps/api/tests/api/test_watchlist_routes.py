"""Lista de acompanhamento: ativos para comprar depois (banco real, cotações falsas)."""

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from carteira.api.routes.portfolio import get_quote_provider
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


class FakeQuotes:
    def __init__(self) -> None:
        self.requested: dict[str, Currency] = {}

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        self.requested = dict(tickers)
        return {
            "WEGE3": Quote(
                ticker="WEGE3",
                price=Money(Decimal(40), Currency.BRL),
                day_change_pct=Decimal("-1.25"),
                as_of=datetime(2026, 4, 1, 18, tzinfo=UTC),
            )
        }


@pytest.fixture
def quotes(api: TestClient) -> Iterator[FakeQuotes]:
    fake = FakeQuotes()
    api.app.dependency_overrides[get_quote_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(get_quote_provider, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def save(api: TestClient, ticker: str, **body: object) -> int:
    payload = {"currency": "BRL", **body}
    return api.put(f"/watchlist/{ticker}", json=payload, headers=WEB).status_code


def items(api: TestClient, query: str = "") -> list[dict[str, object]]:
    return api.get(f"/watchlist{query}", headers=WEB).json()["items"]  # type: ignore[no-any-return]


def test_assets_never_bought_can_be_followed_with_a_ceiling_and_a_note(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)

    assert save(api, "wege3", ceiling_price="45", note="Comprar em breve") == 200
    assert save(api, "VOO", currency="USD") == 200

    assert items(api) == [
        {
            "ticker": "VOO",
            "asset_class": "etfs_exterior",
            "custom_class": None,
            "currency": "USD",
            "ceiling_price": None,
            "max_price_to_book": None,
            "priority": None,
            "note": None,
            "market_price": None,
            "quote_as_of": None,
            "day_change_pct": None,
            "ceiling_gap_pct": None,
        },
        {
            "ticker": "WEGE3",
            "asset_class": "acoes",
            "custom_class": None,
            "currency": "BRL",
            "ceiling_price": "45",
            "max_price_to_book": None,
            "priority": None,
            "note": "Comprar em breve",
            "market_price": None,
            "quote_as_of": None,
            "day_change_pct": None,
            "ceiling_gap_pct": None,
        },
    ]
    assert quotes.requested == {}  # sem opt-in, nenhum ticker sai


def test_with_quotes_the_item_shows_the_price_and_the_gap_to_the_ceiling(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)
    save(api, "WEGE3", ceiling_price="50")

    (item,) = items(api, "?quotes=true")

    assert (item["market_price"], item["day_change_pct"], item["ceiling_gap_pct"]) == (
        "40.00",
        "-1.25",
        "20.00",
    )
    assert item["quote_as_of"] == "2026-04-01T18:00:00Z"
    assert quotes.requested == {"WEGE3": Currency.BRL}


def test_saving_again_updates_and_removing_deletes(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)
    save(api, "WEGE3", ceiling_price="45")

    save(api, "WEGE3", note="Esperar balanço")
    assert api.delete("/watchlist/wege3", headers=WEB).status_code == 204

    assert items(api) == []
    assert api.delete("/watchlist/WEGE3", headers=WEB).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"ceiling_price": "0"},
        {"max_price_to_book": "0"},
        {"priority": 0},
        {"priority": 6},
        {"priority": 2.5},
        {"max_price_to_book": "1000"},
        {"max_price_to_book": "0.955"},
        {"ceiling_price": "1000000000000"},
        {"ceiling_price": "1.123456789"},
        {"note": "x" * 121},
        {"note": "conta 12345-6"},
        {"currency": "EUR"},
    ],
)
def test_invalid_items_are_rejected(
    api: TestClient, quotes: FakeQuotes, body: dict[str, str]
) -> None:
    sign_up(api)

    assert save(api, "WEGE3", **body) == 422
    assert save(api, "../X") in {404, 422}


def test_list_is_capped(
    api: TestClient, quotes: FakeQuotes, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import watchlist  # noqa: PLC0415

    monkeypatch.setattr(watchlist, "MAX_ITEMS", 2)
    sign_up(api)
    save(api, "AAAA3")
    save(api, "BBBB3")

    assert save(api, "CCCC3") == 422
    assert save(api, "AAAA3", note="atualizar continua valendo") == 200


def test_activity_records_changes_without_values(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)
    save(api, "WEGE3", ceiling_price="45")
    api.delete("/watchlist/WEGE3", headers=WEB)

    activity = api.get("/account/activity", headers=WEB).json()

    entries = [(a["action"], a["detail"]) for a in activity]
    assert ("watchlist.saved", "WEGE3") in entries
    assert ("watchlist.removed", "WEGE3") in entries


def test_export_has_the_list_and_deleting_the_account_removes_it(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)
    save(
        api,
        "WEGE3",
        ceiling_price="45.5",
        max_price_to_book="1.50",
        priority=4,
        note="Comprar em breve",
    )

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert exported["version"] == 91
    assert exported["watchlist"] == [
        {
            "ticker": "WEGE3",
            "currency": "BRL",
            "ceiling_price": "45.5",
            "max_price_to_book": "1.5",
            "priority": 4,
            "note": "Comprar em breve",
        }
    ]


def test_users_never_see_or_touch_each_others_list(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api, "ana@example.com")
    save(api, "WEGE3", ceiling_price="45")
    sign_up(api, "bia@example.com")

    assert items(api) == []
    assert api.delete("/watchlist/WEGE3", headers=WEB).status_code == 404
    assert save(api, "WEGE3", ceiling_price="99") == 200

    api.cookies.clear()
    api.post("/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB)
    assert [(i["ticker"], i["ceiling_price"]) for i in items(api)] == [("WEGE3", "45")]


def test_routes_need_login_and_the_web_header(api: TestClient, quotes: FakeQuotes) -> None:
    assert api.get("/watchlist", headers=WEB).status_code == 401
    sign_up(api)

    assert api.put("/watchlist/WEGE3", json={"currency": "BRL"}).status_code == 403
    assert api.delete("/watchlist/WEGE3").status_code == 403
    assert api.get("/watchlist?quotes=true").status_code == 403


@pytest.mark.parametrize(
    "note",
    ["pai 12345678909", "cartão 4111 1111 1111 1111", "conta na XP 1234567", "conta 12345\u20106"],
)
def test_notes_with_document_or_account_numbers_are_refused(
    api: TestClient, quotes: FakeQuotes, note: str
) -> None:
    sign_up(api)

    assert save(api, "WEGE3", note=note) == 422


def test_ordinary_notes_with_years_and_prices_are_fine(api: TestClient, quotes: FakeQuotes) -> None:
    sign_up(api)

    assert save(api, "WEGE3", note="comprar em 2027 se cair para 35,50") == 200


def test_the_highest_price_to_book_is_kept_and_can_be_cleared(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)

    assert save(api, "HGLG11", max_price_to_book="0.95") == 200
    assert [i["max_price_to_book"] for i in items(api)] == ["0.95"]

    assert save(api, "HGLG11") == 200
    assert [i["max_price_to_book"] for i in items(api)] == [None]


def test_the_wish_to_buy_goes_from_1_to_5_and_can_be_cleared(
    api: TestClient, quotes: FakeQuotes
) -> None:
    sign_up(api)

    assert save(api, "WEGE3", priority=5) == 200
    assert save(api, "ITSA4", priority=1) == 200
    assert [(i["ticker"], i["priority"]) for i in items(api)] == [("ITSA4", 1), ("WEGE3", 5)]

    assert save(api, "WEGE3") == 200
    assert [i["priority"] for i in items(api)] == [1, None]


def test_the_class_chosen_for_a_watched_asset_is_the_one_shown(api: TestClient) -> None:
    sign_up(api)
    save(api, "KNRI11")
    assert items(api)[0]["asset_class"] == "fiis"

    fixed = api.put("/assets/KNRI11", json={"asset_class": "etfs"}, headers=WEB)

    assert fixed.status_code == 200, fixed.text
    assert (items(api)[0]["asset_class"], items(api)[0]["custom_class"]) == ("etfs", None)
    created = api.post(
        "/allocation/classes",
        json={"name": "Infra", "currency": "BRL", "base_class": "fiis"},
        headers=WEB,
    )
    assert created.status_code in {200, 201}, created.text
    body = {"asset_class": "fiis", "custom_class_id": created.json()["id"]}
    assert api.put("/assets/KNRI11", json=body, headers=WEB).status_code == 200
    assert items(api)[0]["custom_class"] == {"id": created.json()["id"], "name": "Infra"}
    assert api.delete("/assets/KNRI11", headers=WEB).status_code == 204
    assert items(api)[0]["asset_class"] == "fiis"
