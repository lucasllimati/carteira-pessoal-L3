"""Caixinhas: nome, descrição, saldo com projeção e o total do banco por taxa."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_bank_routes import BANK, PASSWORD, WEB, FakeBank, bank, connect, link, ok, sign_up

pytestmark = pytest.mark.integration
__all__ = ["bank"]

BOX = {
    "name": "Viagem",
    "asset_class": "renda_fixa",
    "institution": "Nubank",
    "indexer": {"kind": "cdi", "rate": "100"},
    "tax_regime": "regressive",
    "is_box": True,
    "description": "Passagens de julho",
    "first_entry": {"entry_date": "2026-12-01", "kind": "deposit", "amount": "1000.00"},
}


def create(api: TestClient, **changes: object) -> str:
    return str(ok(api.post("/holdings", json=BOX | changes, headers=WEB), 201)["id"])


def listed(api: TestClient) -> Any:
    return ok(api.get("/holdings", headers=WEB))


@pytest.mark.parametrize("day", ["2026-12-20", "2026-12-01"])  # também no dia em que começou
def test_box_keeps_name_description_and_what_was_put_in_is_not_yield(
    api: TestClient, day: str
) -> None:
    sign_up(api)
    box = create(api)
    for kind, amount in (("balance", "1510.00"), ("deposit", "500.00")):
        entry = {"entry_date": day, "kind": kind, "amount": amount}
        ok(api.post(f"/holdings/{box}/entries", json=entry, headers=WEB), 201)
    [found] = listed(api)
    assert (found["is_box"], found["description"]) == (True, "Passagens de julho")
    assert (found["current_value"], found["yield_amount"]) == ("1510.00", "10.00")

    # Uma aba antiga, que não conhece os campos, não apaga nada; texto vazio apaga.
    old = {k: v for k, v in BOX.items() if k not in {"is_box", "description", "first_entry"}}
    ok(api.put(f"/holdings/{box}", json=old | {"name": "Férias"}, headers=WEB), 204)
    [found] = listed(api)
    assert (found["name"], found["is_box"], found["description"]) == (
        "Férias",
        True,
        "Passagens de julho",
    )
    ok(api.put(f"/holdings/{box}", json=old | {"description": ""}, headers=WEB), 204)
    assert listed(api)[0]["description"] is None
    exported = ok(api.post("/account/export", json={"password": PASSWORD}, headers=WEB))
    assert exported["holdings"][0]["is_box"] is True


@pytest.mark.parametrize(
    "changes",
    [{"asset_class": "caixa", "tax_regime": None}, {"description": "conta 12345-6"}],
)
def test_what_a_box_refuses(api: TestClient, changes: dict[str, object]) -> None:
    sign_up(api)
    assert api.post("/holdings", json=BOX | changes, headers=WEB).status_code == 422


def cdb(amount: float, balance: float, **more: object) -> dict[str, Any]:
    row = {"type": "FIXED_INCOME", "subtype": "CDB", "name": "CDB - NU FINANCEIRA"}
    return row | {"amount": amount, "balance": balance, "rate": 100, "rateType": "CDI"} | more


def test_the_bank_total_comes_with_the_sync_by_rate(api: TestClient, bank: FakeBank) -> None:
    sign_up(api)
    connect(api)
    bank.invested = [
        cdb(1000.10, 990.05),
        cdb(500.20, 498.0),
        cdb(300, 290, rate=120),
        cdb(70, 70, rateType="IPCA"),
        cdb(50, 50, status="TOTAL_WITHDRAWAL"),
        cdb(9000, 9000, name="CDB BANCO X"),
        cdb(700, 690, name="CDB COFRINHO", issuer="BANCO BTG PACTUAL S.A."),
        {"type": "EQUITY", "name": "NUBANK", "amount": 80, "balance": 80},
    ]
    ok(link(api, (BANK, None)), 201)
    assert ok(api.get("/finance/bank/boxes", headers=WEB)) == []

    ok(api.post("/finance/bank/sync", json={}, headers=WEB))
    found = ok(api.get("/finance/bank/boxes", headers=WEB))
    assert [
        (b["cdi_pct"], b["gross"], b["net"], b["deposits"]) for b in found if b["bank"] == "Nubank"
    ] == [
        ("120", "300.00", "290.00", 1),
        ("100", "1500.30", "1488.05", 2),
        (None, "70.00", "70.00", 1),
    ]

    [other] = [b for b in found if b["bank"] != "Nubank"]
    assert (other["bank"], other["gross"]) == ("BTG Pactual", "700.00")

    # O banco não respondeu: fica o que havia.
    bank.invested = None
    ok(api.post("/finance/bank/sync", json={}, headers=WEB))
    assert ok(api.get("/finance/bank/boxes", headers=WEB)) == found

    # Outra pessoa não vê; desligar apaga.
    api.cookies.clear()
    sign_up(api, "outra@example.com")
    assert ok(api.get("/finance/bank/boxes", headers=WEB)) == []
    ok(
        api.post(
            "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
        )
    )
    ok(api.delete("/finance/bank/access", headers=WEB), 204)
    assert ok(api.get("/finance/bank/boxes", headers=WEB)) == []
