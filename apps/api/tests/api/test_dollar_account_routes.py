"""Conta em dólar: conversão, saldo, resultado, linha do tempo, banco e isolamento (banco real)."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import PASSWORD, WEB, sign_up, spend
from test_tax_foreign_routes import CSV, DIVIDEND, FakeRates

from carteira.api.deps import get_ptax_buy_provider, get_ptax_provider, today

pytestmark = pytest.mark.integration

URL = "/dollar-account"
SELL = FakeRates(
    {
        date(2025, 3, 10): "5.40",
        date(2025, 3, 20): "5.00",
        date(2025, 5, 21): "6.00",
        date(2025, 6, 16): "6.00",
        date(2026, 12, 4): "5.50",
    }
)
BUY = FakeRates({date(2025, 6, 16): "5.99"})
FIRST = {
    "converted_on": "2025-03-10",
    "side": "buy",
    "brl": "5600.00",
    "usd": "1000.00",
    "iof": "60.00",
    "fee": "50.00",
    "institution": "Nomad",
}


@pytest.fixture(autouse=True)
def rates(api: TestClient) -> Iterator[dict[Any, Any]]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[get_ptax_provider] = lambda: SELL
    overrides[get_ptax_buy_provider] = lambda: BUY
    overrides[today] = lambda: date(2026, 12, 4)
    yield overrides
    for key in (get_ptax_provider, get_ptax_buy_provider, today):
        overrides.pop(key, None)


def account(api: TestClient) -> Any:
    done = api.get(URL, headers=WEB)
    assert done.status_code == 200, done.text
    return done.json()


def convert(api: TestClient, **changes: str | None) -> str:
    done = api.post(f"{URL}/conversions", json=FIRST | changes, headers=WEB)
    assert done.status_code == 201, done.text
    return str(done.json()["id"])


def invest(api: TestClient) -> None:
    done = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert done.status_code == 201, done.text
    assert api.post("/income", json=DIVIDEND, headers=WEB).status_code == 201


def test_empty(api: TestClient) -> None:
    sign_up(api)
    found = account(api)
    assert (found["conversions"], found["points"], found["result"]) == ([], [], None)
    assert found["balance_usd"] == "0.00"


def test_the_whole_account(api: TestClient) -> None:
    sign_up(api)
    invest(api)
    convert(api)
    found = account(api)
    [one] = found["conversions"]
    assert (one["paid_rate"], one["official_rate"]) == ("5.6000", "5.4000")
    assert (one["cost"], one["spread"]) == ("200.00", "90.00")
    # 1.000 convertidos, 1.000 em VOO, 600 da venda e 7 do dividendo.
    assert (found["balance_usd"], found["missing_usd"]) == ("607.00", "0.00")
    assert (found["invested_usd"], found["income_usd"]) == ("500.00", "7.00")
    assert found["withheld_brl"] == "18.00"
    # 1.107 dólares a 5,50; 107 vieram do ativo, 0,10 por dólar do câmbio, menos os custos.
    assert found["result"] == {
        "put_in": "5600.00",
        "worth": "6088.50",
        "total": "488.50",
        "asset": "588.50",
        "dollar": "100.00",
        "costs": "200.00",
    }
    # Caso exterior-001: o ganho em reais menos o retido lá fora, até o limite.
    assert found["tax_brl"] == "165.00"
    first, last = found["points"][0], found["points"][-1]
    assert (first["date"], first["put_brl"], first["worth_usd"]) == (
        "2025-03-10",
        "5600.00",
        "1000.00",
    )
    assert (last["date"], last["worth_brl"], last["spread"]) == ("2026-12-04", "6088.50", "90.00")
    assert (last["withheld"], last["tax"]) == ("18.00", "165.00")


def test_without_every_conversion_there_is_no_result(api: TestClient) -> None:
    sign_up(api)
    invest(api)
    convert(api, usd="400.00")
    found = account(api)
    assert (found["missing_usd"], found["result"]) == ("600.00", None)


def test_without_the_central_bank(api: TestClient, rates: dict[Any, Any]) -> None:
    rates[get_ptax_provider] = lambda: None
    sign_up(api)
    convert(api)
    found = account(api)
    [one] = found["conversions"]
    assert (one["paid_rate"], one["official_rate"], one["cost"]) == ("5.6000", None, None)
    assert (found["rate"], found["result"], found["points"][-1]["worth_brl"]) == (None, None, None)


def test_edit_delete_and_bad_amounts(api: TestClient) -> None:
    sign_up(api)
    key = convert(api)
    one = f"{URL}/conversions/{key}"
    assert api.put(one, json=FIRST | {"usd": "900.00"}, headers=WEB).status_code == 204
    assert account(api)["balance_usd"] == "900.00"
    for bad in ({"iof": "5600.00"}, {"converted_on": "2026-12-05"}, {"usd": "0"}, {"side": "x"}):
        assert api.put(one, json=FIRST | bad, headers=WEB).status_code == 422, bad
    assert api.delete(one, headers=WEB).status_code == 204
    assert api.delete(one, headers=WEB).status_code == 404
    assert account(api)["conversions"] == []


def test_the_bank_entry(api: TestClient) -> None:
    bank = sign_up(api)
    spend(api, bank, "-5599.00", "PIX NOMAD", day="2025-03-10")
    entry = spend(api, bank, "-5600.00", "PIX NOMAD", day="2025-03-11")
    key = convert(api)
    one = f"{URL}/conversions/{key}"
    assert [e["id"] for e in api.get(f"{one}/entries", headers=WEB).json()] == [entry]
    assert api.put(f"{one}/entry", json={"entry_id": entry}, headers=WEB).status_code == 204
    assert account(api)["conversions"][0]["entry_id"] == entry
    rows = api.get("/finance/transactions", params={"month": "2025-03"}, headers=WEB).json()
    items = rows["items"] if isinstance(rows, dict) else rows
    linked = next(item for item in items if item["id"] == entry)
    assert (linked["title"], linked["reconciled"]) == ("Compra de dólar", True)
    # Já ligado a uma: outra conversão igual não o acha.
    twin = convert(api)
    assert api.get(f"{URL}/conversions/{twin}/entries", headers=WEB).json() == []
    again = f"{URL}/conversions/{twin}/entry"
    assert api.put(again, json={"entry_id": entry}, headers=WEB).status_code == 409
    # Mudar o valor solta; apagar o lançamento também.
    assert api.put(one, json=FIRST | {"brl": "5700.00"}, headers=WEB).status_code == 204
    assert account(api)["conversions"][0]["entry_id"] is None
    assert api.put(again, json={"entry_id": entry}, headers=WEB).status_code == 204
    assert api.delete(f"/finance/transactions/{entry}", headers=WEB).status_code == 204
    left = account(api)["conversions"]
    assert [item["entry_id"] for item in left] == [None, None]


def test_only_mine_and_only_this_portfolio(api: TestClient) -> None:
    bank = sign_up(api)
    entry = spend(api, bank, "-5600.00", "PIX NOMAD", day="2025-03-10")
    key = convert(api)
    other = api.post("/portfolios", json={"name": "Outra"}, headers=WEB).json()["id"]
    elsewhere = WEB | {"x-carteira-portfolio": other}
    assert api.get(URL, headers=elsewhere).json()["conversions"] == []
    one = f"{URL}/conversions/{key}"
    assert api.delete(one, headers=elsewhere).status_code == 404

    api.cookies.clear()
    person = {"email": "bia@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=person, headers=WEB).status_code == 201
    assert account(api)["conversions"] == []
    assert api.put(one, json=FIRST, headers=WEB).status_code == 404
    assert api.delete(one, headers=WEB).status_code == 404
    assert api.get(f"{one}/entries", headers=WEB).status_code == 404
    assert api.put(f"{one}/entry", json={"entry_id": entry}, headers=WEB).status_code == 404
    assert api.delete(f"{one}/entry", headers=WEB).status_code == 404
    mine = convert(api)
    link = f"{URL}/conversions/{mine}/entry"
    assert api.put(link, json={"entry_id": entry}, headers=WEB).status_code == 409
    assert api.get(URL).status_code in {400, 403}
