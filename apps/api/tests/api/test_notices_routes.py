"""Comunicados dos ativos da pessoa (banco real, CVM falsa)."""

from collections.abc import Iterator, Mapping, Sequence
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.routes.notices import get_notice_provider
from carteira.domain.portfolio.notices import Notice, NoticeKind

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "https://www.rad.cvm.gov.br/x"


class FakeCvm:
    def __init__(self) -> None:
        self.found: dict[str, Sequence[Notice]] = {
            "ABCD": [
                Notice("ipe-2", date(2026, 12, 20), NoticeKind.RELEVANT, "Aquisição", URL),
                Notice(
                    "ipe-1", date(2026, 12, 1), NoticeKind.MEETING, "Edital", URL, date(2027, 1, 20)
                ),
            ],
            "WXYZ": [Notice("ipe-9", date(2026, 12, 21), NoticeKind.OTHER, "De outra", URL)],
        }

    def notices(self) -> Mapping[str, Sequence[Notice]]:
        return self.found


@pytest.fixture
def cvm(api: TestClient) -> Iterator[FakeCvm]:
    fake = FakeCvm()
    api.app.dependency_overrides[get_notice_provider] = lambda: fake  # type: ignore[attr-defined]
    yield fake
    api.app.dependency_overrides.pop(get_notice_provider, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def watch(api: TestClient, ticker: str) -> None:
    body = {"currency": "BRL"}
    assert api.put(f"/watchlist/{ticker}", json=body, headers=WEB).status_code == 200


def buy(api: TestClient, ticker: str) -> None:
    trade = {
        "ticker": ticker,
        "side": "buy",
        "quantity": "10",
        "unit_price": "10.00",
        "trade_date": "2026-03-02",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201


def listed(api: TestClient) -> dict[str, Any]:
    response = api.get("/notices", headers=WEB)
    assert response.status_code == 200
    return response.json()  # type: ignore[no-any-return]


def mark(api: TestClient, keys: list[str], status: str | None) -> int:
    body = {"keys": keys, "status": status}
    return api.put("/notices/marks", json=body, headers=WEB).status_code


def test_one_line_per_notice_even_with_two_codes_of_the_company(
    api: TestClient, cvm: FakeCvm
) -> None:
    sign_up(api)
    buy(api, "ABCD3")
    watch(api, "ABCD4")

    body = listed(api)

    assert (body["available"], body["published_until"]) == (True, "2026-12-21")
    assert [item["key"] for item in body["items"]] == ["ipe-2", "ipe-1"]
    first, meeting = body["items"]
    assert first["tickers"] == ["ABCD3", "ABCD4"]
    assert (first["watched"], first["status"]) == (False, None)
    assert meeting["event_day"] == "2027-01-20"


def test_the_mark_stays_after_the_notice_leaves_the_source(api: TestClient, cvm: FakeCvm) -> None:
    sign_up(api)
    watch(api, "ABCD3")
    assert mark(api, ["ipe-2"], "later") == 204
    assert mark(api, ["ipe-2"], "seen") == 204

    cvm.found = {}
    body = listed(api)

    assert body["available"] is False
    [kept] = body["items"]
    assert (kept["title"], kept["url"], kept["status"]) == ("Aquisição", URL, "seen")
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert [row["key"] for row in exported["notice_marks"]] == ["ipe-2"]
    assert mark(api, ["ipe-2"], None) == 204
    assert listed(api)["items"] == []


def test_only_notices_of_the_persons_assets_can_be_marked(api: TestClient, cvm: FakeCvm) -> None:
    sign_up(api)
    watch(api, "ABCD3")
    assert mark(api, ["ipe-1", "ipe-9"], "seen") == 404
    assert [item["status"] for item in listed(api)["items"]] == [None, None]
    assert mark(api, [], "seen") == 422
    assert mark(api, ["ipe-1"], "lido") == 422


def test_marks_are_private(api: TestClient, cvm: FakeCvm) -> None:
    sign_up(api)
    watch(api, "ABCD3")
    assert mark(api, ["ipe-1", "ipe-2"], "skipped") == 204

    sign_up(api, "bia@example.com")
    assert listed(api)["items"] == []
    assert mark(api, ["ipe-1"], None) == 404
    watch(api, "ABCD3")
    assert [item["status"] for item in listed(api)["items"]] == [None, None]


def test_login_and_the_web_header_are_required(api: TestClient, cvm: FakeCvm) -> None:
    api.cookies.clear()
    assert api.get("/notices", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/notices").status_code == 403
