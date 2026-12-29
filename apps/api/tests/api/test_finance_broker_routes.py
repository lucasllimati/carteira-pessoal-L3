"""O extrato da corretora vira categoria e provento, só com o OK, e só o da pessoa."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, sign_up, spend

from carteira.api.deps import today

pytestmark = pytest.mark.integration

URL = "/finance/broker-credits"
FII = "Rendimentos de Clientes HGLG11 S/ 100"
JCP = "Juros S/ Capital de Clientes ITSA4 S/ 100"
LENT = "Credito de Reembolso de Evento BRITSAACNPR7"


@pytest.fixture(autouse=True)
def on_day(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 12, 29)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def broker(api: TestClient) -> str:
    body = {"name": "Rico Investimentos", "institution": "rico", "opening_date": "2026-01-01"}
    done = api.post("/finance/accounts", json=body, headers=WEB)
    assert done.status_code == 201, done.text
    return str(done.json()["id"])


def get(api: TestClient) -> Any:
    done = api.get(URL, headers=WEB)
    assert done.status_code == 200, done.text
    return done.json()


def post(api: TestClient, path: str, body: dict[str, Any] | None = None) -> Any:
    return api.post(f"{URL}/{path}", json=body, headers=WEB)


def incomes(api: TestClient) -> list[dict[str, Any]]:
    found = api.get("/income", headers=WEB).json()["events"]
    return sorted(found, key=lambda e: (e["ticker"], e["reimbursement"]))


def test_what_fell_is_registered_once_and_only_with_the_ok(api: TestClient) -> None:
    sign_up(api)
    account = broker(api)
    keys = [
        spend(api, account, "110.00", FII, day="2026-12-14"),
        spend(api, account, "28.68", JCP, day="2026-12-07"),
        spend(api, account, "57.36", LENT, day="2026-12-07"),
    ]

    assert {c["status"] for c in get(api)["credits"]} == {"missing"}
    assert incomes(api) == []
    assert post(api, "register", {"transaction_ids": keys}).json() == {"done": 3}

    fii, jcp, lent = incomes(api)
    assert (fii["ticker"], fii["kind"], fii["amount"], fii["quantity"]) == (
        "HGLG11",
        "rendimento",
        "110.00",
        "100",
    )
    # O tipo do reembolso vem do provento pago no mesmo dia.
    assert (jcp["kind"], lent["kind"], lent["reimbursement"]) == ("jcp", "jcp", True)
    assert {c["status"] for c in get(api)["credits"]} == {"registered"}
    assert post(api, "register", {"transaction_ids": keys}).status_code == 409
    assert len(incomes(api)) == 3


def test_another_value_is_shown_and_never_changed(api: TestClient) -> None:
    sign_up(api)
    paid = {"ticker": "HGLG11", "kind": "rendimento", "pay_date": "2026-12-14", "amount": "100.00"}
    assert api.post("/income", json=paid, headers=WEB).status_code == 201
    key = spend(api, broker(api), "110.00", FII, day="2026-12-14")

    [credit] = get(api)["credits"]
    assert (credit["status"], credit["amount"], credit["recorded"]) == (
        "different",
        "110.00",
        "100.00",
    )
    assert post(api, "register", {"transaction_ids": [key]}).status_code == 409


def test_what_was_expected_and_did_not_fall_is_shown(api: TestClient) -> None:
    sign_up(api)
    # Antes do extrato, sem crédito no meio dele, e ainda dentro da folga.
    for day in ("2026-10-14", "2026-12-15", "2026-12-28"):
        paid = {"ticker": "MXRF11", "kind": "rendimento", "pay_date": day, "amount": "10.00"}
        assert api.post("/income", json=paid, headers=WEB).status_code == 201
    assert get(api)["absent"] == []  # sem extrato da corretora, nada é cobrado

    spend(api, broker(api), "110.00", FII, day="2026-12-14")

    found = get(api)
    assert found["since"] == "2026-12-14"
    assert [(a["ticker"], a["pay_date"], a["estimated"]) for a in found["absent"]] == [
        ("MXRF11", "2026-12-15", False)
    ]


def test_the_old_lines_are_arranged_and_own_money_stays_out(api: TestClient) -> None:
    bank = sign_up(api)
    account = broker(api)
    spend(api, account, "110.00", FII, day="2026-12-14")
    spend(api, account, "700.00", "Ted Bco 001 - Recebimento de Ted - SPB", day="2026-12-14")
    spend(api, account, "-500.00", "Operações em Bolsa Liq D+2 NC. 1", day="2026-12-14")
    pix = spend(api, bank, "50.00", "Pix recebido de Fulano", day="2026-12-14")

    assert get(api)["loose"] == 3
    assert post(api, "arrange").json() == {"done": 3}
    assert get(api)["loose"] == 0

    names = {c["id"]: c["name"] for c in api.get("/finance/categories", headers=WEB).json()}
    rows = api.get("/finance/transactions", params={"month": "2026-12"}, headers=WEB).json()
    items = rows["items"] if isinstance(rows, dict) else rows
    found = {row["amount"]: names.get(row["category_id"]) for row in items}
    assert found == {
        "110.00": "Rendimentos",
        "700.00": "Movimento da corretora",
        "-500.00": "Movimento da corretora",
        "50.00": None,  # Pix no banco do dia a dia não é da corretora
    }
    assert next(r for r in items if r["id"] == pix)["category_id"] is None


def test_only_mine(api: TestClient) -> None:
    sign_up(api)
    key = spend(api, broker(api), "110.00", FII, day="2026-12-14")
    api.cookies.clear()
    sign_up(api, "outra@example.com")

    assert get(api) == {"credits": [], "absent": [], "since": None, "loose": 0}
    assert post(api, "register", {"transaction_ids": [key]}).status_code == 409
    assert post(api, "arrange").json() == {"done": 0}
