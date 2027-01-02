"""Por que comprei: motivo, lembrete de seis meses, exportação e isolamento."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/purchase-reasons"
TODAY = datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def buy(api: TestClient, ticker: str = "ITSA4") -> None:
    trade = {
        "ticker": ticker,
        "side": "buy",
        "quantity": "10",
        "unit_price": "10",
        "trade_date": "2026-01-15",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201


def body(**changes: object) -> dict[str, object]:
    return {
        "ticker": "itsa4",
        "bought_on": "2026-01-15",
        "reason": "Dividendos constantes",
        **changes,
    }


def test_a_reason_is_kept_with_the_day_to_reread(api: TestClient) -> None:
    sign_up(api)
    buy(api)
    recent = TODAY - timedelta(days=10)

    created = api.post(URL, json=body(bought_on=recent.isoformat()), headers=WEB)
    old = api.post(URL, json=body(bought_on="2020-01-10"), headers=WEB).json()

    assert created.status_code == 201, created.text
    item = created.json()
    assert (item["ticker"], item["reason"]) == ("ITSA4", "Dividendos constantes")
    assert 160 < (date.fromisoformat(item["reread_on"]) - recent).days < 190
    # Compra antiga: o lembrete não nasce vencido.
    assert date.fromisoformat(old["reread_on"]) > TODAY
    assert api.get(URL, headers=WEB).json() == [item, old]


def test_rereading_moves_the_reminder_and_deleting_removes(api: TestClient) -> None:
    sign_up(api)
    buy(api)
    url = f"{URL}/{api.post(URL, json=body(bought_on='2020-01-10'), headers=WEB).json()['id']}"

    again = api.post(f"{url}/reread", headers=WEB).json()
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert (date.fromisoformat(again["reread_on"]) - TODAY).days > 170
    assert [r["reason"] for r in exported["purchase_reasons"]] == ["Dividendos constantes"]
    assert api.delete(url, headers=WEB).status_code == 204
    assert api.get(URL, headers=WEB).json() == []


@pytest.mark.parametrize(
    "wrong",
    [
        {"reason": "   "},
        {"reason": "x" * 501},
        {"reason": "conta 12345678-9 no banco"},
        {"bought_on": (TODAY + timedelta(days=3)).isoformat()},
    ],
)
def test_what_does_not_fit_is_refused(api: TestClient, wrong: dict[str, object]) -> None:
    sign_up(api)
    buy(api)
    assert api.post(URL, json=body(**wrong), headers=WEB).status_code == 422


def test_only_the_owner_and_only_assets_of_the_portfolio(api: TestClient) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)
    buy(api)
    url = f"{URL}/{api.post(URL, json=body(), headers=WEB).json()['id']}"
    assert api.post(URL, json=body(ticker="VALE3"), headers=WEB).status_code == 404

    sign_up(api, "bia@example.com")

    assert api.get(URL, headers=WEB).json() == []
    assert api.post(f"{url}/reread", headers=WEB).status_code == 404
    assert api.delete(url, headers=WEB).status_code == 404


def test_a_planned_purchase_waits_and_then_is_done_or_dropped(api: TestClient) -> None:
    sign_up(api)
    waiting = body(ticker="WEGE3", wait_days=7, exit_rule="Se a dívida dobrar")

    item = api.post(URL, json=waiting, headers=WEB).json()

    end = (TODAY + timedelta(days=7)).isoformat()
    assert (item["state"], item["wait_until"], item["reread_on"]) == ("waiting", end, end)
    assert item["exit_rule"] == "Se a dívida dobrar"
    url = f"{URL}/{item['id']}"
    review = {"verdict": "right"}
    assert api.post(f"{url}/review", json=review, headers=WEB).status_code == 422
    assert api.post(f"{url}/reread", headers=WEB).status_code == 422
    dropped = api.post(f"{url}/decide", json={"done": False}, headers=WEB).json()
    assert (dropped["state"], dropped["bought_on"]) == ("dropped", TODAY.isoformat())
    assert api.post(f"{url}/decide", json={"done": True}, headers=WEB).status_code == 422


def test_reviewing_keeps_the_result_and_exports_it(api: TestClient) -> None:
    sign_up(api)
    buy(api)
    item = api.post(URL, json=body(action="sell"), headers=WEB).json()
    url = f"{URL}/{item['id']}"

    seen = api.post(
        f"{url}/review", json={"verdict": "partly", "lesson": "Vendi com medo"}, headers=WEB
    ).json()
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert (item["action"], item["state"], item["verdict"]) == ("sell", "done", None)
    assert (seen["verdict"], seen["lesson"], seen["reviewed_on"]) == (
        "partly",
        "Vendi com medo",
        TODAY.isoformat(),
    )
    assert exported["purchase_reasons"][0]["verdict"] == "partly"
    account = {"verdict": "right", "lesson": "conta 12345678-9 no banco"}
    assert api.post(f"{url}/review", json=account, headers=WEB).status_code == 422


def test_selling_needs_the_asset_and_others_cannot_decide(api: TestClient) -> None:
    sign_up(api)
    assert api.post(URL, json=body(action="sell", wait_days=1), headers=WEB).status_code == 404
    item = api.post(URL, json=body(wait_days=1), headers=WEB).json()

    sign_up(api, "bia@example.com")

    url = f"{URL}/{item['id']}"
    assert api.post(f"{url}/decide", json={"done": True}, headers=WEB).status_code == 404
    assert api.post(f"{url}/review", json={"verdict": "right"}, headers=WEB).status_code == 404
