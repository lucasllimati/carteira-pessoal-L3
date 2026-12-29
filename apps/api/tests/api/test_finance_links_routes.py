"""Pagamento de fatura contando como gasto e movimentos do extrato que vão para uma caixinha."""

from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_cards_routes import (
    WEB,
    card,
    checking,
    fixed_today,
    invoice,
    sign_up,
    spend,
)

pytestmark = pytest.mark.integration
__all__ = ["fixed_today"]

BOX = {
    "name": "Viagem",
    "asset_class": "renda_fixa",
    "institution": "Inter",
    "indexer": {"kind": "cdi", "rate": "100"},
    "is_box": True,
    "first_entry": {"entry_date": "2026-11-01", "kind": "balance", "amount": "1000.00"},
}


def got(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json() if response.content else None


def bills(api: TestClient) -> Any:
    return got(api.get("/finance/bill-payments?month=2026-11", headers=WEB))


def pay(api: TestClient, transaction: str, card_id: str) -> Any:
    path = f"/finance/bill-payments/{transaction}"
    return api.put(path, json={"card_id": card_id}, headers=WEB)


def spent(api: TestClient) -> str:
    totals = got(api.get("/finance/summary?month=2026-11", headers=WEB))["totals"]
    return f"{sum(Decimal(t['total']) for t in totals if t['kind'] == 'expense'):.2f}"


def test_a_bill_payment_counted_as_spending_becomes_a_transfer(api: TestClient) -> None:
    sign_up(api)
    account, nubank = checking(api), card(api)
    spend(api, nubank, "2026-11-05", "-300.00", "Mercado")
    payment = spend(api, account, "2026-11-11", "-300.00", "Pagamento de fatura")
    assert spent(api) == "600.00"

    [found] = bills(api)
    assert found["transaction"]["id"] == payment
    assert found["card_id"] == nubank
    got(pay(api, payment, nubank))

    assert bills(api) == []
    assert spent(api) == "300.00"
    assert invoice(api, nubank, "2026-11")["paid"] == "300.00"
    assert pay(api, payment, nubank).status_code == 409


def test_the_payment_the_card_statement_brought_is_reused(api: TestClient) -> None:
    sign_up(api)
    account, nubank = checking(api), card(api)
    spend(api, nubank, "2026-11-05", "-300.00", "Mercado")
    spend(api, nubank, "2026-11-12", "300.00", "Pagamento recebido")
    payment = spend(api, account, "2026-11-11", "-300.00", "Pagamento de fatura")

    got(pay(api, payment, nubank))

    rows = got(api.get(f"/finance/transactions?month=2026-11&account_id={nubank}", headers=WEB))
    rows = rows["items"] if isinstance(rows, dict) else rows
    assert len(rows) == 2


def test_without_purchases_in_the_app_the_payment_keeps_counting(api: TestClient) -> None:
    sign_up(api)
    account = checking(api)
    spend(api, account, "2026-11-11", "-300.00", "Pagamento de fatura")
    assert bills(api) == []
    card(api)
    assert bills(api) == []


def test_two_cards_and_no_bank_in_the_text_the_person_chooses(api: TestClient) -> None:
    sign_up(api)
    account, one, two = checking(api), card(api), card(api, name="Outro cartão")
    for each in (one, two):
        spend(api, each, "2026-11-05", "-10.00", "Mercado")
    spend(api, account, "2026-11-11", "-10.00", "Pagamento de fatura")
    [found] = bills(api)
    assert found["card_id"] is None
    assert set(found["card_ids"]) == {one, two}


def moves(api: TestClient) -> Any:
    return got(api.get("/finance/box-moves", headers=WEB))


def put_in(api: TestClient, transaction: str, box: str) -> Any:
    path = f"/finance/box-moves/{transaction}"
    return api.put(path, json={"box_id": box}, headers=WEB)


def box(api: TestClient, **changes: object) -> str:
    return str(got(api.post("/holdings", json=BOX | changes, headers=WEB), 201)["id"])


def test_what_the_statement_shows_moves_the_box(api: TestClient) -> None:
    sign_up(api)
    account = checking(api)
    trip = box(api)
    spend(api, account, "2026-11-01", "-50.00", "Dinheiro guardado Cofrinho")  # já no saldo
    stored = spend(api, account, "2026-11-05", "-200.00", "Dinheiro guardado Cofrinho")
    taken = spend(api, account, "2026-11-08", "80.00", "Resgate Cofrinho")
    lunch = spend(api, account, "2026-11-09", "-30.00", "Almoço")

    assert [(m["transaction"]["id"], m["box_id"]) for m in moves(api)["moves"]] == [
        (taken, trip),
        (stored, trip),
    ]
    for each in (stored, taken):
        got(put_in(api, each, trip), 204)

    assert moves(api)["moves"] == []
    [held] = got(api.get("/holdings", headers=WEB))
    assert (held["current_value"], held["yield_amount"]) == ("1120.00", "0.00")
    assert put_in(api, stored, trip).status_code == 409  # uma vez só
    assert put_in(api, lunch, trip).status_code == 409

    # Apagado do histórico, volta para a lista.
    entries = got(api.get(f"/holdings/{trip}", headers=WEB))["entries"]
    entry = next(e["id"] for e in entries if e["kind"] == "deposit")
    got(api.delete(f"/holdings/{trip}/entries/{entry}", headers=WEB), 204)
    assert [m["transaction"]["id"] for m in moves(api)["moves"]] == [stored]


def test_a_newer_balance_already_has_the_move(api: TestClient) -> None:
    sign_up(api)
    account = checking(api)
    old = box(api)
    entry = {"entry_date": "2026-11-10", "kind": "balance", "amount": "10.00"}
    new = box(api, name="Reserva", institution="Nubank", first_entry=entry)
    stored = spend(api, account, "2026-11-05", "-200.00", "Dinheiro guardado Cofrinho")
    [found] = moves(api)["moves"]
    assert found["box_ids"] == [old]
    assert put_in(api, stored, new).status_code == 409


def test_someone_else_gets_404(api: TestClient) -> None:
    sign_up(api)
    account, nubank, trip = checking(api), card(api), box(api)
    spend(api, nubank, "2026-11-05", "-300.00", "Mercado")
    payment = spend(api, account, "2026-11-11", "-300.00", "Pagamento de fatura")
    stored = spend(api, account, "2026-11-05", "-200.00", "Dinheiro guardado Cofrinho")

    sign_up(api, "outra@example.com")
    assert bills(api) == []
    assert moves(api) == {"boxes": [], "moves": []}
    assert pay(api, payment, nubank).status_code == 404
    assert put_in(api, stored, trip).status_code == 404
    # O que é dela com o que é de outra pessoa.
    mine, own_card, own_box = checking(api), card(api), box(api)
    own = spend(api, mine, "2026-11-11", "-300.00", "Pagamento de fatura")
    own_move = spend(api, mine, "2026-11-05", "-1.00", "Dinheiro guardado Cofrinho")
    assert pay(api, own, nubank).status_code == 404
    assert pay(api, payment, own_card).status_code == 404
    assert put_in(api, own_move, trip).status_code == 404
    assert put_in(api, stored, own_box).status_code == 404


def test_a_goal_follows_a_box(api: TestClient) -> None:
    sign_up(api)
    trip = box(api)
    goal = {"name": "Viagem", "target": "5000.00", "saved": "0", "holding_id": trip}
    got(api.post("/objectives", json=goal, headers=WEB), 201)
    [saved] = got(api.get("/objectives", headers=WEB))
    assert (saved["holding_id"], saved["account_id"]) == (trip, None)
    assert (saved["box"], saved["saved"]) == ("Viagem", "1000.00")

    both = goal | {"account_id": checking(api)}
    assert api.post("/objectives", json=both, headers=WEB).status_code == 422
    plain = box(api, is_box=False)
    assert (
        api.post("/objectives", json=goal | {"holding_id": plain}, headers=WEB).status_code == 404
    )

    got(api.delete(f"/holdings/{trip}", headers=WEB), 204)
    assert got(api.get("/objectives", headers=WEB))[0]["holding_id"] is None

    sign_up(api, "outra@example.com")
    assert (
        api.post("/objectives", json=goal | {"holding_id": plain}, headers=WEB).status_code == 404
    )
