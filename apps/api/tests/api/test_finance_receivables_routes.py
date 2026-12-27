"""A receber: lembrete, gasto dividido, avulso, todo mês, exportação e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_finance_reconciliation_routes import PASSWORD, WEB, link, sign_up, spend

pytestmark = pytest.mark.integration

URL = "/finance/receivables"
EMPTY: dict[str, list[object]] = {"given_up": [], "open": [], "received": []}
LOAN = {"who": "Bia", "note": "almoço", "amount": "50.00", "remind_on": "2026-12-05"}


def listed(api: TestClient) -> Any:
    found = api.get(URL, headers=WEB)
    assert found.status_code == 200, found.text
    return found.json()


def create(api: TestClient, **changes: object) -> str:
    created = api.post(URL, json={**LOAN, **changes}, headers=WEB)
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def split(api: TestClient, account: str, own: str = "500.00") -> str:
    market = spend(api, account, "-1500.00", "Mercado", "Mercado")
    share = api.put(f"/finance/reconciliation/{market}/share", json={"own_share": own}, headers=WEB)
    assert share.status_code == 204
    return market


def test_a_split_expense_waits_until_the_money_comes_back(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account)
    [item] = listed(api)["open"]
    assert (item["id"], item["amount"], item["remind_on"]) == (None, "1000.00", None)

    create(api, expense_id=market, amount=None)
    [item] = listed(api)["open"]
    assert (item["who"], item["amount"], item["expense"]["id"]) == ("Bia", "1000.00", market)
    summary = api.get("/finance/summary?month=2026-11", headers=WEB).json()
    assert summary["receivable"] == "1000.00"

    link(api, market, spend(api, account, "400.00", "Pix Bia"))
    assert listed(api)["open"][0]["amount"] == "600.00"
    link(api, market, spend(api, account, "600.00", "Pix Caio"))
    assert listed(api) == EMPTY


def test_a_loose_loan_is_received_and_can_come_back(api: TestClient) -> None:
    sign_up(api)
    loan = create(api)
    received = f"{URL}/{loan}/received"
    assert api.put(received, headers=WEB).status_code == 204
    found = listed(api)
    assert found["open"] == []
    assert [r["who"] for r in found["received"]] == ["Bia"]
    assert api.put(received, headers=WEB).status_code == 409

    assert api.delete(received, headers=WEB).status_code == 204
    assert [r["id"] for r in listed(api)["open"]] == [loan]
    assert api.delete(f"{URL}/{loan}", headers=WEB).status_code == 204
    assert listed(api) == EMPTY


def test_every_month_moves_to_the_next_one(api: TestClient) -> None:
    sign_up(api)
    loan = create(api, monthly=True, remind_on="2026-01-31")
    assert api.put(f"{URL}/{loan}/received", headers=WEB).status_code == 204
    assert listed(api)["open"][0]["remind_on"] == "2026-02-28"


def test_what_is_refused(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account)
    whole = spend(api, account, "-30.00", "Feira", "Mercado")
    create(api, expense_id=market, amount=None)

    def status(**changes: object) -> int:
        return api.post(URL, json={**LOAN, **changes}, headers=WEB).status_code

    assert status(expense_id=market) == 409  # já tem lembrete
    assert status(expense_id=whole) == 409  # não falta receber nada
    assert status(amount=None) == 422
    assert status(who="   ") == 422
    reminder = listed(api)["open"][0]["id"]
    assert api.put(f"{URL}/{reminder}/received", headers=WEB).status_code == 409


def test_who_owes_is_sealed_and_exported(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    loan = create(api)
    change = {**LOAN, "who": "Caio", "amount": "70.00"}
    assert api.put(f"{URL}/{loan}", json=change, headers=WEB).status_code == 204
    with engine.connect() as connection:
        raw = connection.execute(text("SELECT who, note FROM finance_receivables")).one()
    assert b"Caio" not in bytes(raw.who)
    assert b"almo" not in bytes(raw.note)
    [exported] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "finance"
    ]["receivables"]
    assert (exported["who"], exported["amount"]) == ("Caio", "70.00")


def test_another_person_sees_and_changes_nothing(api: TestClient) -> None:
    market = split(api, sign_up(api))
    loan = create(api)
    sign_up(api, "bia@example.com")

    assert listed(api) == EMPTY
    assert api.put(f"{URL}/{loan}", json=LOAN, headers=WEB).status_code == 404
    assert api.put(f"{URL}/{loan}/received", headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{loan}/received", headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{loan}", headers=WEB).status_code == 404
    body = {**LOAN, "expense_id": market, "amount": None}
    assert api.post(URL, json=body, headers=WEB).status_code == 404


def test_giving_up_a_split_makes_the_part_mine_and_can_be_undone(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account)
    reminder = create(api, expense_id=market, amount=None)
    link(api, market, spend(api, account, "400.00", "Pix Bia"))
    path = f"{URL}/{reminder}/given-up"

    def spent() -> str:
        found = api.get("/finance/summary?month=2026-11", headers=WEB).json()["totals"]
        return next(str(t["total"]) for t in found if t["kind"] == "expense")

    before = spent()
    assert api.put(path, headers=WEB).status_code == 204
    found = listed(api)
    assert found["open"] == []
    assert [(g["who"], g["amount"], g["expense"]["id"]) for g in found["given_up"]] == [
        ("Bia", "600.00", market)
    ]
    assert abs(float(spent())) - abs(float(before)) == 600
    assert api.put(path, headers=WEB).status_code == 409
    assert api.put(f"{URL}/{reminder}", json=LOAN, headers=WEB).status_code == 409

    assert api.delete(path, headers=WEB).status_code == 204
    assert spent() == before
    assert listed(api)["open"][0]["amount"] == "600.00"
    assert api.delete(path, headers=WEB).status_code == 409


def test_giving_up_the_whole_expense(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account, "0.00")
    reminder = create(api, expense_id=market, amount=None)
    path = f"{URL}/{reminder}/given-up"
    assert api.put(path, headers=WEB).status_code == 204
    assert listed(api)["open"] == []
    # Dividiu de novo: o lembrete antigo dá lugar ao novo.
    share = {"own_share": "1000.00"}
    api.put(f"/finance/reconciliation/{market}/share", json=share, headers=WEB)
    assert listed(api)["open"][0]["amount"] == "500.00"
    create(api, expense_id=market, amount=None)
    assert listed(api)["given_up"] == []


def test_giving_up_a_loan(api: TestClient) -> None:
    sign_up(api)
    loan = create(api, monthly=True)
    assert api.put(f"{URL}/{loan}/given-up", headers=WEB).status_code == 204
    summary = api.get("/finance/summary?month=2026-11", headers=WEB).json()
    assert summary["receivable"] == "0.00"
    assert api.put(f"{URL}/{loan}/received", headers=WEB).status_code == 409
    assert api.delete(f"{URL}/{loan}/given-up", headers=WEB).status_code == 204
    assert [i["id"] for i in listed(api)["open"]] == [loan]


def test_the_payment_is_recognized_and_only_linked_when_confirmed(api: TestClient) -> None:
    account = sign_up(api)
    market = split(api, account)
    reminder = create(api, expense_id=market, amount=None)
    pix = spend(api, account, "1000.00", "Pix recebido - BIA SOUZA", day="2026-11-25")
    [item] = listed(api)["open"]
    assert (item["payment"]["id"], item["amount"], item["since"]) == (
        pix,
        "1000.00",
        item["expense"]["posted_on"],
    )
    body = {"income_id": pix}
    assert api.put(f"{URL}/{reminder}/received", json=body, headers=WEB).status_code == 204
    assert listed(api)["open"] == []


def test_a_part_of_a_loan_lowers_what_is_missing(api: TestClient) -> None:
    account = sign_up(api)
    loan = create(api)
    path = f"{URL}/{loan}/received"
    part = spend(api, account, "20.00", "Pix Bia", day="2026-12-26")
    big = spend(api, account, "80.00", "Pix Bia", day="2026-12-26")
    assert api.put(path, json={"income_id": big}, headers=WEB).status_code == 409
    assert api.put(path, json={"income_id": part}, headers=WEB).status_code == 204
    assert listed(api)["open"][0]["amount"] == "30.00"
    assert api.put(path, json={"income_id": part}, headers=WEB).status_code == 409  # já usada


def test_a_loan_written_down_at_night_is_not_from_tomorrow(api: TestClient, engine: Engine) -> None:
    account = sign_up(api)
    create(api, remind_on="2026-12-30")
    with engine.begin() as connection:  # 22h em Brasília já é o dia seguinte em UTC
        connection.execute(
            text("UPDATE finance_receivables SET created_at = '2026-12-27 01:00:00+00'")
        )
    pix = spend(api, account, "50.00", "Pix BIA", day="2026-12-26")
    [item] = listed(api)["open"]
    assert (item["since"], item["payment"]["id"]) == ("2026-12-26", pix)


def test_another_person_cannot_give_up_or_lend_an_entry(api: TestClient) -> None:
    account = sign_up(api)
    loan = create(api)
    pix = spend(api, account, "50.00", "Pix")
    sign_up(api, "bia@example.com")
    assert api.put(f"{URL}/{loan}/given-up", headers=WEB).status_code == 404
    assert api.delete(f"{URL}/{loan}/given-up", headers=WEB).status_code == 404
    mine = create(api)
    body = {"income_id": pix}
    assert api.put(f"{URL}/{mine}/received", json=body, headers=WEB).status_code == 404


def test_a_session_and_the_app_are_required(api: TestClient) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)
    assert api.post(URL, json=LOAN).status_code == 403
