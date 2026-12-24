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


def test_an_uncategorized_credit_on_the_card_is_not_income(api: TestClient) -> None:
    """Pode ser estorno ou o pagamento da fatura: sem a categoria da compra, não é receita nem
    desconto do gasto. Fica à parte até a pessoa dizer o que é."""
    sign_up(api)
    card_id = card(api, checking(api))
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")
    refund = spend(api, card_id, "2026-11-06", "20.00", "Estorno Mercado")
    params = {"month": "2026-11"}

    summary = api.get("/finance/summary", params=params, headers=WEB).json()

    assert [(t["kind"], t["total"]) for t in summary["totals"]] == [("expense", "100.00")]
    assert summary["card_credits"] == [{"currency": "BRL", "total": "20.00", "count": 1}]
    assert (summary["trend"][-1]["income"], summary["trend"][-1]["expense"]) == ("0.00", "100.00")
    days = api.get("/finance/days", params=params, headers=WEB).json()
    assert [(d["day"], d["income"], d["expense"]) for d in days] == [
        ("2026-11-05", "0.00", "100.00")
    ]

    # Com a categoria da compra, o estorno abate o gasto e sai do aviso.
    names = {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}
    url = f"/finance/transactions/{refund}"
    api.patch(url, json={"category_id": names["Mercado"]}, headers=WEB)
    after = api.get("/finance/summary", params=params, headers=WEB).json()
    assert after["card_credits"] == []
    assert after["trend"][-1]["expense"] == "80.00"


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


def test_an_early_or_partial_payment_counts_for_the_invoice(api: TestClient) -> None:
    """Pago pelo saldo do cartão: antecipado (antes do fechamento) e em partes."""
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")
    early = {"from_account_id": payer, "amount": "40.00", "posted_on": "2026-11-08"}
    rest = {"from_account_id": payer, "amount": "60.00", "posted_on": "2026-11-15"}

    api.post(f"/finance/cards/{card_id}/payments", json=early, headers=WEB)
    partial = invoice(api, card_id, "2026-11")
    api.post(f"/finance/cards/{card_id}/payments", json=rest, headers=WEB)
    full = invoice(api, card_id, "2026-11")

    assert (partial["paid"], partial["status"]) == ("40.00", "closed")
    assert (full["paid"], full["status"]) == ("100.00", "paid")


def test_the_same_payment_twice_is_refused(api: TestClient) -> None:
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")
    body = {"from_account_id": payer, "amount": "100.00", "posted_on": "2026-11-15"}

    first = api.post(f"/finance/cards/{card_id}/payments", json=body, headers=WEB)
    again = api.post(f"/finance/cards/{card_id}/payments", json=body, headers=WEB)

    assert (first.status_code, again.status_code) == (201, 409)


def test_an_archived_account_does_not_pay(api: TestClient) -> None:
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)
    archived = {
        "name": "Conta Inter",
        "institution": "inter",
        "opening_date": "2026-11-01",
        "archived": True,
    }
    api.put(f"/finance/accounts/{payer}", json=archived, headers=WEB)
    body = {"from_account_id": payer, "amount": "10.00", "posted_on": "2026-11-15"}

    assert api.post(f"/finance/cards/{card_id}/payments", json=body, headers=WEB).status_code == 409


def test_a_payment_from_the_statement_not_linked_yet_is_flagged(api: TestClient) -> None:
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")
    spend(api, payer, "2026-11-15", "-100.00", "Pagamento fatura")
    spend(api, card_id, "2026-11-15", "100.00", "Pagamento recebido")

    assert invoice(api, card_id, "2026-11")["pending_transfers"] == 1


def test_a_month_out_of_the_calendar_is_a_validation_error(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api)

    response = api.get(
        f"/finance/cards/{card_id}/invoice", params={"month": "9999-12"}, headers=WEB
    )

    assert response.status_code == 422


def test_turning_the_payer_into_a_card_clears_it(api: TestClient) -> None:
    sign_up(api)
    payer = checking(api)
    card_id = card(api, payer)
    as_card = {
        "name": "Conta Inter",
        "institution": "inter",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
        "closing_day": 5,
        "due_day": 12,
    }

    assert api.put(f"/finance/accounts/{payer}", json=as_card, headers=WEB).status_code == 204

    accounts = {a["id"]: a for a in api.get("/finance/accounts", headers=WEB).json()}
    assert accounts[card_id]["payment_account_id"] is None


def test_the_preview_of_a_spreadsheet_brings_its_header(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api)
    content = (TABLES / "nubank-cartao.csv").read_bytes()

    preview = upload(api, card_id, content, preview=True).json()  # type: ignore[attr-defined]

    assert (preview["origin"], preview["headers"]) == ("table", ["date", "title", "amount"])
    assert len(preview["sample"]) == 4


def test_remembered_columns_that_do_not_fit_fall_back_to_the_ready_model(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api)
    generic = (TABLES / "banco-colunas.csv").read_bytes()
    columns = {"date": "Data", "description": "Histórico", "debit": "Débito", "credit": "Crédito"}
    assert upload(api, card_id, generic, mapping=columns).status_code == 201  # type: ignore[attr-defined]

    preview = upload(api, card_id, (TABLES / "nubank-cartao.csv").read_bytes(), preview=True).json()  # type: ignore[attr-defined]

    assert preview["needs_mapping"] is False
    assert preview["mapping"]["description"] == "title"


def test_a_column_that_looks_like_an_account_number_is_refused(api: TestClient) -> None:
    sign_up(api)
    bank = checking(api)
    content = b"Data;Agencia 1234 conta 56789-0;Valor\n03/11/2026;x;-1,00\n"
    columns = {"date": "Data", "description": "Agencia 1234 conta 56789-0", "amount": "Valor"}

    response = upload(api, bank, content, preview=True, mapping=columns)

    assert response.status_code == 422  # type: ignore[attr-defined]


def test_a_spreadsheet_with_row_ids_imported_twice_adds_nothing(api: TestClient) -> None:
    sign_up(api)
    bank = checking(api)
    content = (TABLES / "nubank-conta.csv").read_bytes()

    first = upload(api, bank, content).json()  # type: ignore[attr-defined]
    again = upload(api, bank, content + b"\n").json()  # type: ignore[attr-defined]

    assert (first["inserted"], again["inserted"]) == (2, 0)


def test_another_person_cannot_preview_into_my_account(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = checking(api)
    sign_up(api, "bia@example.com")
    columns = {"date": "Data", "description": "Histórico", "debit": "Débito", "credit": "Crédito"}

    response = upload(
        api, ana_bank, (TABLES / "banco-colunas.csv").read_bytes(), preview=True, mapping=columns
    )

    assert response.status_code == 404  # type: ignore[attr-defined]


def test_purchases_before_the_card_opening_date_still_count(api: TestClient) -> None:
    """Cartão cadastrado hoje e fatura antiga importada depois: a fatura não vira paga."""
    sign_up(api)
    body = {
        "name": "Cartão Novo",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_date": "2026-11-30",
        "closing_day": 10,
        "due_day": 17,
    }
    card_id = api.post("/finance/accounts", json=body, headers=WEB).json()["id"]
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")

    result = invoice(api, card_id, "2026-11")

    assert (result["total"], result["paid"], result["status"]) == ("100.00", "0.00", "closed")


def test_the_limit_counts_today_debt_and_the_installments_still_to_come(
    api: TestClient,
) -> None:
    sign_up(api)
    card_id = card(api)
    spend(api, card_id, "2026-11-05", "-300.00", "Loja Fictícia Parcela 1/3")
    spend(api, card_id, "2026-11-06", "-500.00", "Mercado")

    limit = invoice(api, card_id, "2026-11")["limit"]

    # deve 800 hoje + 2 parcelas de 300 ainda por vir = 1400 de 5000.
    assert limit == {
        "limit": "5000.00",
        "used": "1400.00",
        "available": "3600.00",
        "pct_used": "28.0",
        "status": "ok",
    }


def test_a_card_without_a_limit_has_no_limit_block(api: TestClient) -> None:
    sign_up(api)
    body = {
        "name": "Cartão sem limite",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
        "closing_day": 10,
        "due_day": 17,
    }
    card_id = api.post("/finance/accounts", json=body, headers=WEB).json()["id"]

    assert invoice(api, card_id, "2026-11")["limit"] is None


def test_a_debt_older_than_the_longest_installment_plan_still_counts(api: TestClient) -> None:
    sign_up(api)
    card_id = card(api)
    spend(api, card_id, "2021-03-02", "-700.00", "Compra antiga")
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")

    found = invoice(api, card_id, "2026-11")

    # A linha antiga não é lida, mas o que se deve dela entra no limite comprometido.
    assert found["total"] == "100.00"
    assert found["limit"]["used"] == "800.00"  # type: ignore[index]


def test_the_card_balance_counts_purchases_before_the_opening_date(api: TestClient) -> None:
    """Regra do dono: tudo o que foi importado conta; o saldo inicial é só dívida de fora."""
    sign_up(api)
    body = {
        "name": "Cartão Novo",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_date": "2026-11-30",
        "opening_balance": "-50.00",
        "closing_day": 10,
        "due_day": 17,
    }
    card_id = api.post("/finance/accounts", json=body, headers=WEB).json()["id"]
    spend(api, card_id, "2026-11-05", "-100.00", "Mercado")

    found = next(a for a in api.get("/finance/accounts", headers=WEB).json() if a["id"] == card_id)

    assert found["balance"] == "-150.00"


def leap_card(api: TestClient) -> str:
    body = {
        "name": "Cartão Fecha 29",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_date": "2026-11-01",
        "closing_day": 29,
        "due_day": 5,
    }
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_a_card_closing_on_the_29th_closes_on_29_february_in_a_leap_year(api: TestClient) -> None:
    sign_up(api)
    card_id = leap_card(api)
    spend(api, card_id, "2024-02-28", "-10.00", "Mercado")
    spend(api, card_id, "2024-02-29", "-20.00", "Farmácia")  # dia do fechamento: a seguinte

    march = invoice(api, card_id, "2024-03")
    april = invoice(api, card_id, "2024-04")

    assert (march["closing"], march["due"], march["total"]) == ("2024-02-29", "2024-03-05", "10.00")
    assert (april["closing"], april["due"], april["total"]) == ("2024-03-29", "2024-04-05", "20.00")


def test_a_card_closing_on_the_29th_closes_on_28_february_otherwise(api: TestClient) -> None:
    sign_up(api)
    card_id = leap_card(api)
    spend(api, card_id, "2025-02-27", "-10.00", "Mercado")
    spend(api, card_id, "2025-02-28", "-20.00", "Farmácia")  # o último dia já é o fechamento

    march = invoice(api, card_id, "2025-03")
    april = invoice(api, card_id, "2025-04")

    assert (march["closing"], march["due"], march["total"]) == ("2025-02-28", "2025-03-05", "10.00")
    assert (april["closing"], april["due"], april["total"]) == ("2025-03-29", "2025-04-05", "20.00")
