"""Dinheiro que só mudou de conta, nos dois sentidos, a partir de um lançamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_entries_routes import new_card, read
from test_finance_month_links_routes import second_account
from test_finance_reconciliation_routes import WEB, flow, sign_up, spend

pytestmark = pytest.mark.integration


def move(api: TestClient, entry: str, account: str) -> Any:
    return api.put(f"/finance/moved/{entry}", json={"account_id": account}, headers=WEB)


def in_account(api: TestClient, account: str) -> list[dict[str, Any]]:
    found = api.get("/finance/transactions?month=2026-11", headers=WEB).json()
    return [t for t in found if t["account_id"] == account]


def test_a_withdrawal_from_the_broker_is_not_new_income(api: TestClient) -> None:
    account = sign_up(api)
    broker = second_account(api)
    pix = spend(api, account, "500.00", "Saque da corretora", "Outras receitas")
    assert flow(api) == ("500.00", "0.00")

    assert move(api, pix, broker).status_code == 200

    assert flow(api) == ("0.00", "0.00")
    [other] = in_account(api, broker)
    assert (other["amount"], other["description"]) == ("-500.00", "Transferência para Conta")
    assert other["transfer_id"] == read(api, pix)["transaction"]["transfer_id"] is not None


def test_what_the_statement_already_brought_is_linked_not_repeated(api: TestClient) -> None:
    account = sign_up(api)
    broker = second_account(api)
    sent = spend(api, account, "-300.00", "TED enviada", day="2026-11-10")
    arrived = spend(api, broker, "300.00", "TED recebida", day="2026-11-11")

    assert move(api, sent, broker).status_code == 200

    assert [t["id"] for t in in_account(api, broker)] == [arrived]
    assert move(api, sent, broker).status_code == 409  # já é transferência


def test_refuses_the_same_account_a_card_as_source_and_other_people(api: TestClient) -> None:
    account = sign_up(api)
    card = new_card(api)
    into, bought = spend(api, account, "50.00", "Pix"), spend(api, card, "-50.00", "Loja")
    assert move(api, into, account).status_code == 409
    assert move(api, into, card).status_code == 409
    assert move(api, bought, account).status_code == 409

    mine = sign_up(api, "bia@example.com")
    assert move(api, into, mine).status_code == 404
    own = spend(api, mine, "-10.00", "Pix")
    assert move(api, own, account).status_code == 404
