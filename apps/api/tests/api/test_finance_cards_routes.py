"""Finanças F2: cartão de crédito (fatura, pagamento, parcelas), OFX de cartão e planilhas
CSV/XLSX com colunas mapeadas. Dados sintéticos."""

import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TABLES = Path(__file__).parents[1] / "fixtures" / "finance_table"


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 11, 12)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def checking(api: TestClient, name: str = "Conta Inter") -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-11-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def card(api: TestClient, payer: str | None = None, name: str = "Cartão Nubank") -> str:
    body = {
        "name": name,
        "institution": "nubank",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
        "closing_day": 10,
        "due_day": 17,
        "credit_limit": "5000.00",
        "payment_account_id": payer,
    }
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def spend(api: TestClient, account_id: str, day: str, amount: str, text: str) -> str:
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": text}
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def invoice(api: TestClient, card_id: str, month: str) -> dict[str, object]:
    response = api.get(f"/finance/cards/{card_id}/invoice", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def upload(
    api: TestClient,
    account_id: str,
    content: bytes,
    *,
    preview: bool = False,
    mapping: dict[str, object] | None = None,
) -> object:
    data: dict[str, str] = {"account_id": account_id}
    if mapping is not None:
        data["mapping"] = json.dumps(mapping)
    return api.post(
        "/finance/imports/preview" if preview else "/finance/imports",
        data=data,
        files={"file": ("x.csv", content, "application/octet-stream")},
        headers=WEB,
    )


def test_a_card_needs_its_days_and_a_non_card_payer(api: TestClient) -> None:
    sign_up(api)
    other_card = card(api)
    base = {
        "name": "Outro",
        "institution": "itau",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
    }

    assert api.post("/finance/accounts", json=base, headers=WEB).status_code == 422
    with_card_payer = {**base, "closing_day": 5, "due_day": 12, "payment_account_id": other_card}
    assert api.post("/finance/accounts", json=with_card_payer, headers=WEB).status_code == 422


def test_purchases_fall_in_the_invoice_of_their_closing(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api, checking(api))
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")
    spend(api, card_id, "2026-11-06", "20.00", "Estorno Mercado")
    spend(api, card_id, "2026-11-10", "-50.00", "Farmácia")  # dia do fechamento: a seguinte

    november = invoice(api, card_id, "2026-11")
    december = invoice(api, card_id, "2026-12")

    assert (november["closing"], november["due"], november["total"]) == (
        "2026-11-10",
        "2026-11-17",
        "80.00",
    )
    assert november["status"] == "closed"  # hoje = 12/11: fechou, vence dia 17
    assert (december["total"], december["status"]) == ("50.00", "open")


def test_paying_the_invoice_is_a_transfer_and_marks_it_paid(api: TestClient) -> None:
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")
    body = {"from_account_id": payer, "amount": "100.00", "posted_on": "2026-11-15"}

    paid = api.post(f"/finance/cards/{card_id}/payments", json=body, headers=WEB)

    assert paid.status_code == 201
    assert invoice(api, card_id, "2026-11")["status"] == "paid"
    summary = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()
    assert [(t["kind"], t["total"]) for t in summary["totals"]] == [("expense", "100.00")]


def test_remaining_installments_show_in_the_next_invoices(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api)
    spend(api, card_id, "2026-11-05", "-300.00", "Loja Fictícia Parcela 1/3")

    december = invoice(api, card_id, "2026-12")
    january = invoice(api, card_id, "2027-01")

    assert [(p["number"], p["amount"]) for p in december["projected"]] == [(2, "-300.00")]
    assert [p["number"] for p in january["projected"]] == [3]
    assert december["total"] == "0.00"  # previstas não somam no total


def test_card_and_bank_statements_go_to_the_right_kind_of_account(api: TestClient) -> None:
    sign_up(api)
    bank, card_id = checking(api), card(api)
    card_ofx = (
        b"<OFX><CCSTMTRS><CURDEF>BRL<CCACCTFROM><ACCTID>5555444433332222</CCACCTFROM>"
        b"<STMTTRN><DTPOSTED>20261103<TRNAMT>-12,50<FITID>C1<MEMO>Padaria</STMTTRN>"
        b"</CCSTMTRS></OFX>"
    )
    bank_ofx = (
        b"<OFX><STMTRS><CURDEF>BRL<STMTTRN><DTPOSTED>20261103<TRNAMT>-1,00<FITID>B1"
        b"<MEMO>x</STMTTRN></STMTRS></OFX>"
    )

    assert upload(api, bank, card_ofx).status_code == 409  # type: ignore[attr-defined]
    assert upload(api, card_id, bank_ofx).status_code == 409  # type: ignore[attr-defined]
    response = upload(api, card_id, card_ofx)
    assert response.status_code == 201  # type: ignore[attr-defined]


def test_a_known_spreadsheet_is_mapped_and_remembered(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api)
    content = (TABLES / "nubank-cartao.csv").read_bytes()

    preview = upload(api, card_id, content, preview=True).json()  # type: ignore[attr-defined]
    result = upload(api, card_id, content).json()  # type: ignore[attr-defined]

    assert preview["mapping"]["invert"] is True
    assert (result["inserted"], [e["line"] for e in result["errors"]]) == (3, [5])
    assert invoice(api, card_id, "2026-11")["total"] == "92.40"  # 12,50 + 99,90 - 20,00


def test_an_unknown_spreadsheet_asks_for_columns_then_remembers_them(api: TestClient) -> None:
    sign_up(api)
    bank = checking(api)
    content = (TABLES / "banco-colunas.csv").read_bytes()

    first = upload(api, bank, content, preview=True).json()  # type: ignore[attr-defined]
    refused = upload(api, bank, content)
    mapping = {"date": "Data", "description": "Histórico", "debit": "Débito", "credit": "Crédito"}
    imported = upload(api, bank, content, mapping=mapping)
    again = upload(api, bank, content + b"\n05/11/2026;Padaria;5,00;\n", preview=True).json()  # type: ignore[attr-defined]

    assert (first["needs_mapping"], first["headers"]) == (
        True,
        ["Data", "Histórico", "Débito", "Crédito"],
    )
    assert refused.status_code == 422  # type: ignore[attr-defined]
    assert imported.json()["inserted"] == 2  # type: ignore[attr-defined]
    assert [r["duplicate"] for r in again["rows"]] == [True, True, False]


def test_cards_belong_to_their_owner(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = checking(api)
    ana_card = card(api, ana_bank)
    sign_up(api, "bia@example.com")
    bia_card = card(api)
    payment = {"from_account_id": ana_bank, "amount": "10.00", "posted_on": "2026-11-15"}

    assert (
        api.get(
            f"/finance/cards/{ana_card}/invoice", params={"month": "2026-11"}, headers=WEB
        ).status_code
        == 404
    )
    assert (
        api.post(f"/finance/cards/{ana_card}/payments", json=payment, headers=WEB).status_code
        == 404
    )
    assert (
        api.post(f"/finance/cards/{bia_card}/payments", json=payment, headers=WEB).status_code
        == 404
    )
    stolen_payer = {
        "name": "Cartão 2",
        "institution": "itau",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
        "closing_day": 5,
        "due_day": 12,
        "payment_account_id": ana_bank,
    }
    assert api.post("/finance/accounts", json=stolen_payer, headers=WEB).status_code == 404


def test_deleting_the_paying_account_clears_it_from_the_card(api: TestClient) -> None:
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)

    assert api.delete(f"/finance/accounts/{payer}", headers=WEB).status_code == 204

    [item] = api.get("/finance/accounts", headers=WEB).json()
    assert (item["id"], item["payment_account_id"]) == (card_id, None)
