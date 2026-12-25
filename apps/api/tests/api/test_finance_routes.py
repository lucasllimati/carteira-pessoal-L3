"""Finanças F1 (ADR 0014): contas, categorias, lançamentos, regras, transferências, OFX,
resumo e isolamento entre pessoas. Dados sintéticos (fixtures/ofx)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
FIXTURES = Path(__file__).parents[1] / "fixtures" / "ofx"
V1 = (FIXTURES / "banco-v1.ofx").read_bytes()
V2 = (FIXTURES / "banco-v2.ofx").read_bytes()


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def login(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200


def account(api: TestClient, name: str = "Conta Inter", opening: str = "100.00") -> str:
    body = {
        "name": name,
        "institution": "inter",
        "opening_balance": opening,
        "opening_date": "2026-11-01",
    }
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def accounts(api: TestClient) -> dict[str, dict[str, object]]:
    return {a["name"]: a for a in api.get("/finance/accounts", headers=WEB).json()}


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(api: TestClient, account_id: str, amount: str, description: str, day: str = "05") -> str:
    body = {
        "account_id": account_id,
        "posted_on": f"2026-11-{day}",
        "amount": amount,
        "description": description,
    }
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def upload(
    api: TestClient, account_id: str, content: bytes, *, preview: bool = False, name: str = "x.ofx"
) -> dict[str, object]:
    path = "/finance/imports/preview" if preview else "/finance/imports"
    response = api.post(
        path,
        data={"account_id": account_id},
        files={"file": (name, content, "application/octet-stream")},
        headers=WEB,
    )
    assert response.status_code in {200, 201}, response.text
    return response.json()  # type: ignore[no-any-return]


def transactions(api: TestClient, **query: str) -> list[dict[str, object]]:
    params = {"month": "2026-11", **query}
    response = api.get("/finance/transactions", params=params, headers=WEB)
    return response.json()  # type: ignore[no-any-return]


def test_an_account_starts_with_its_opening_balance(api: TestClient) -> None:
    sign_up(api)
    account(api)

    [item] = api.get("/finance/accounts", headers=WEB).json()

    assert (item["balance"], item["last4"], item["transactions"]) == ("100.00", None, 0)


def test_a_manual_entry_moves_the_balance_and_its_text_is_encrypted(
    api: TestClient, engine: Engine
) -> None:
    sign_up(api)
    account_id = account(api)

    spend(api, account_id, "-30.50", "PIX para Fulano Fictício")

    assert accounts(api)["Conta Inter"]["balance"] == "69.50"
    [item] = transactions(api, month="2026-11")
    assert item["description"] == "PIX para Fulano Fictício"
    with engine.connect() as connection:
        raw = connection.scalar(text("SELECT description FROM finance_transactions"))
    assert b"Fulano" not in bytes(raw)


def test_the_whole_year_lists_every_month_of_it_and_only_mine(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    for day in ("2025-12-31", "2026-01-01", "2026-12-31", "2027-01-01"):
        body = {
            "account_id": account_id,
            "posted_on": day,
            "amount": "-1.00",
            "description": f"Gasto {day}",
        }
        assert api.post("/finance/transactions", json=body, headers=WEB).status_code == 201

    year = transactions(api, month="2026-06", whole_year="true")

    assert sorted(str(item["posted_on"]) for item in year) == ["2026-01-01", "2026-12-31"]
    assert transactions(api, month="2026-06") == []
    api.cookies.clear()
    sign_up(api, "outra@example.com")
    assert transactions(api, month="2026-06", whole_year="true") == []


def test_default_categories_and_deleting_moves_to_the_fallback(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    names = categories(api)
    assert len(names) == 30
    tx = spend(api, account_id, "-10.00", "Pet shop")
    api.patch(f"/finance/transactions/{tx}", json={"category_id": names["Pets"]}, headers=WEB)

    assert api.delete(f"/finance/categories/{names['Pets']}", headers=WEB).status_code == 204

    [item] = transactions(api)
    assert item["category_id"] == names["Outros"]
    assert api.delete(f"/finance/categories/{names['Outros']}", headers=WEB).status_code == 409


def test_ofx_preview_then_import_without_duplicates(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api, opening="0.00")

    preview = upload(api, account_id, V1, preview=True)
    first = upload(api, account_id, V1)
    again = upload(api, account_id, V1)

    assert [r["duplicate"] for r in preview["rows"]] == [False] * 4  # type: ignore[union-attr]
    assert [e["line"] for e in preview["errors"]] == [5]  # type: ignore[union-attr]
    assert (first["inserted"], again["already_imported"]) == (4, True)
    item = accounts(api)["Conta Inter"]
    assert (item["balance"], item["bank_balance"], item["last4"]) == ("3708.20", "3754.10", "3456")
    preview_again = upload(api, account_id, V1 + b"\n", preview=True)
    assert all(r["duplicate"] for r in preview_again["rows"])  # type: ignore[union-attr]
    assert upload(api, account_id, V1 + b"\n")["inserted"] == 0


def test_a_statement_of_another_account_is_refused(api: TestClient) -> None:
    sign_up(api)
    inter = account(api)
    upload(api, inter, V1)
    other = account(api, "Conta Itaú")
    upload(api, other, V2)

    preview = upload(api, inter, V2, preview=True)
    response = api.post(
        "/finance/imports",
        data={"account_id": inter},
        files={"file": ("x.ofx", V2, "application/octet-stream")},
        headers=WEB,
    )

    assert (preview["account_mismatch"], preview["other_account_id"]) == (True, other)
    assert response.status_code == 409


def test_apply_to_similar_creates_a_rule_and_manual_choices_stay(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    upload(api, account_id, V1)
    names = categories(api)
    bakery = [t for t in transactions(api) if "Padaria" in str(t["description"])]
    body = {"transaction_id": bakery[0]["id"], "category_id": names["Alimentação"]}

    result = api.post("/finance/rules", json=body, headers=WEB).json()

    assert result["recategorized"] == 1
    after = {t["id"]: t for t in transactions(api)}
    assert after[bakery[0]["id"]]["category_source"] == "manual"
    assert after[bakery[1]["id"]]["category_source"] == "rule"
    [rule] = api.get("/finance/rules", headers=WEB).json()
    assert rule["pattern"] == "COMPRA NO DEBITO - PADARIA PAO QUENTE"
    new = spend(api, account_id, "-12.00", "Compra no débito - Padaria Pão Quente 2")
    assert {t["id"]: t for t in transactions(api)}[new]["category_id"] == names["Alimentação"]

    assert api.delete(f"/finance/rules/{rule['id']}", headers=WEB).json()["recategorized"] == 2
    after = {t["id"]: t for t in transactions(api)}
    assert after[bakery[0]["id"]]["category_source"] == "manual"
    assert after[bakery[1]["id"]]["category_id"] is None


def test_rows_from_the_bank_only_change_category_and_note(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    result = upload(api, account_id, V1)
    item = transactions(api)[0]
    body = {
        "account_id": account_id,
        "posted_on": "2026-11-01",
        "amount": "-1.00",
        "description": "x",
    }

    assert api.put(f"/finance/transactions/{item['id']}", json=body, headers=WEB).status_code == 409
    assert api.delete(f"/finance/transactions/{item['id']}", headers=WEB).status_code == 409
    note = {"category_id": None, "note": "conferir", "change_note": True}
    assert (
        api.patch(f"/finance/transactions/{item['id']}", json=note, headers=WEB).status_code == 204
    )
    assert {t["id"]: t for t in transactions(api)}[item["id"]]["note"] == "conferir"
    assert api.delete(f"/finance/imports/{result['import_id']}", headers=WEB).status_code == 204
    assert transactions(api) == []


def test_a_transfer_is_suggested_linked_and_left_out_of_the_month(api: TestClient) -> None:
    sign_up(api)
    a, b = account(api, "Conta A"), account(api, "Conta B")
    out = spend(api, a, "-500.00", "TED enviada", day="03")
    inn = spend(api, b, "500.00", "TED recebida", day="04")
    spend(api, a, "-20.00", "Farmácia")

    [suggestion] = api.get("/finance/transfers/suggestions", headers=WEB).json()
    assert (suggestion["outgoing"]["id"], suggestion["incoming"]["id"]) == (out, inn)
    link = api.post("/finance/transfers", json={"outgoing": out, "incoming": inn}, headers=WEB)
    assert link.status_code == 201

    summary = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()
    assert [(t["kind"], t["total"]) for t in summary["totals"]] == [("expense", "20.00")]
    assert summary["transfer_suggestions"] == 0
    group = link.json()["id"]
    assert api.delete(f"/finance/transfers/{group}", headers=WEB).status_code == 204
    assert len(api.get("/finance/transfers/suggestions", headers=WEB).json()) == 1


def test_the_month_summary_adds_by_category_and_refunds_reduce_spending(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    names = categories(api)
    for amount in ("-100.00", "-50.00", "30.00"):
        tx = spend(api, account_id, amount, "Loja de roupas")
        api.patch(
            f"/finance/transactions/{tx}", json={"category_id": names["Compras"]}, headers=WEB
        )
    spend(api, account_id, "2000.00", "Salário")

    summary = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()

    totals = {(t["category_id"], t["kind"]): t["total"] for t in summary["totals"]}
    assert totals[(names["Compras"], "expense")] == "120.00"
    assert totals[(None, "income")] == "2000.00"


def test_the_summary_brings_six_months_of_income_and_spending(api: TestClient) -> None:
    """Receitas e gastos dos 6 meses até o escolhido (mês sem movimento vem zerado);
    transferência não conta e estorno abate o gasto, como no resumo do mês."""
    sign_up(api)
    body = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-06-01"}
    bank = api.post("/finance/accounts", json=body, headers=WEB).json()["id"]
    savings = account(api, "Poupança")
    shopping = categories(api)["Compras"]
    for day, amount in [
        ("2026-06-10", "-80.00"),
        ("2026-09-02", "1500.00"),
        ("2026-09-20", "-200.00"),
        ("2026-09-21", "50.00"),
    ]:
        tx = {"account_id": bank, "posted_on": day, "amount": amount, "description": "Loja"}
        tx_id = api.post("/finance/transactions", json=tx, headers=WEB).json()["id"]
        if day.startswith("2026-09-2"):
            api.patch(f"/finance/transactions/{tx_id}", json={"category_id": shopping}, headers=WEB)
    out = spend(api, bank, "-300.00", "TED", day="03")
    into = spend(api, savings, "300.00", "TED", day="03")
    api.post("/finance/transfers", json={"outgoing": out, "incoming": into}, headers=WEB)

    summary = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()

    flows = [(p["month"], p["income"], p["expense"]) for p in summary["trend"]]
    assert flows == [
        ("2026-06", "0.00", "80.00"),
        ("2026-07", "0.00", "0.00"),
        ("2026-08", "0.00", "0.00"),
        ("2026-09", "1500.00", "150.00"),
        ("2026-10", "0.00", "0.00"),
        ("2026-11", "0.00", "0.00"),
    ]
    assert {p["currency"] for p in summary["trend"]} == {"BRL"}
    # A base do gasto médio: os 12 meses fechados antes do mês, pelas mesmas regras.
    closed = [(p["month"], p["expense"]) for p in summary["closed"]]
    assert [m for m, _ in closed] == [f"2025-{m:02d}" for m in (11, 12)] + [
        f"2026-{m:02d}" for m in range(1, 11)
    ]
    assert dict(closed)["2026-06"] == "80.00"
    assert dict(closed)["2026-09"] == "150.00"


def test_a_summary_month_near_the_calendar_limits_is_a_validation_error(
    api: TestClient,
) -> None:
    """Fora de 1971 a 2099, as contas de datas (janela de 6 meses, ±3 dias das
    transferências) chegariam aos limites do calendário."""
    sign_up(api)
    account(api)

    for month in ("1900-02", "1970-12", "2100-01"):
        response = api.get("/finance/summary", params={"month": month}, headers=WEB)
        assert response.status_code == 422, month


def test_finance_belongs_to_its_owner(api: TestClient) -> None:
    """Isolamento: B não vê nem mexe em nada de A (404), nem importa na conta de A."""
    sign_up(api, "ana@example.com")
    account_id = account(api)
    result = upload(api, account_id, V1)
    tx = spend(api, account_id, "-5.00", "Café")
    names = categories(api)
    api.post(
        "/finance/rules",
        json={"transaction_id": tx, "category_id": names["Alimentação"]},
        headers=WEB,
    )
    [rule] = api.get("/finance/rules", headers=WEB).json()
    sign_up(api, "bia@example.com")

    assert api.get("/finance/accounts", headers=WEB).json() == []
    assert transactions(api) == []
    assert api.get("/finance/rules", headers=WEB).json() == []
    assert api.get("/finance/imports", headers=WEB).json() == []
    put_body = {"name": "x", "institution": "inter", "opening_date": "2026-11-01"}
    for method, path, body in [
        ("PUT", f"/finance/accounts/{account_id}", put_body),
        ("DELETE", f"/finance/accounts/{account_id}", None),
        ("PATCH", f"/finance/transactions/{tx}", {"category_id": None}),
        ("DELETE", f"/finance/transactions/{tx}", None),
        ("PATCH", f"/finance/categories/{names['Pets']}", {"name": "Bichos"}),
        ("DELETE", f"/finance/categories/{names['Pets']}", None),
        ("DELETE", f"/finance/rules/{rule['id']}", None),
        ("DELETE", f"/finance/imports/{result['import_id']}", None),
    ]:
        response = api.request(method, path, json=body, headers=WEB)
        assert response.status_code == 404, (method, path, response.status_code)
    preview = api.post(
        "/finance/imports/preview",
        data={"account_id": account_id},
        files={"file": ("x.ofx", V1, "application/octet-stream")},
        headers=WEB,
    )
    assert preview.status_code == 404
    login(api, "ana@example.com")
    assert len(transactions(api)) == 5
    assert accounts(api)["Conta Inter"]["transactions"] == 5


def test_files_that_are_not_ofx_or_too_big_are_refused(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)

    def send(content: bytes) -> int:
        return api.post(
            "/finance/imports",
            data={"account_id": account_id},
            files={"file": ("x.ofx", content, "application/octet-stream")},
            headers=WEB,
        ).status_code

    assert send(b"data;valor\n1;2\n") == 422
    assert send(b"<OFX>" + b" " * (2 * 1024 * 1024)) == 413


def test_accounts_have_a_ceiling(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sign_up(api)
    monkeypatch.setattr("carteira.application.finance.accounts.MAX_ACCOUNTS", 1)
    account(api)

    body = {"name": "Outra", "institution": "itau", "opening_date": "2026-11-01"}
    assert api.post("/finance/accounts", json=body, headers=WEB).status_code == 422


def test_deleting_an_account_with_entries_needs_the_word(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    spend(api, account_id, "-1.00", "x")

    assert api.delete(f"/finance/accounts/{account_id}", headers=WEB).status_code == 409
    word = {"confirmation": "APAGAR"}
    response = api.request("DELETE", f"/finance/accounts/{account_id}", json=word, headers=WEB)
    assert response.status_code == 204
    assert transactions(api) == []


def test_finance_needs_login_and_the_web_header(api: TestClient) -> None:
    api.cookies.clear()
    assert api.get("/finance/accounts", headers=WEB).status_code == 401
    sign_up(api)
    assert api.get("/finance/accounts").status_code == 403


def test_the_export_carries_finance_decrypted_for_its_owner(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    upload(api, account_id, V1)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["version"] == 55
    finance = body["finance"]
    assert [a["name"] for a in finance["accounts"]] == ["Conta Inter"]
    assert finance["accounts"][0]["last4"] == "3456"
    assert "number_mac" not in finance["accounts"][0]
    assert len(finance["transactions"]) == 4
    assert "PIX ENVIADO - Pessoa Fictícia" in {t["description"] for t in finance["transactions"]}
    assert all("dedupe_key" not in t for t in finance["transactions"])
    assert len(finance["imports"]) == 1


def ofx(*rows: str, currency: str = "BRL", account_number: str = "55555-1") -> bytes:
    body = "".join(rows)
    return (
        f"<OFX><STMTRS><CURDEF>{currency}<BANKACCTFROM><ACCTID>{account_number}</BANKACCTFROM>"
        f"<BANKTRANLIST>{body}</BANKTRANLIST></STMTRS></OFX>"
    ).encode()


def line(fitid: str, amount: str, memo: str = "Compra", day: str = "10") -> str:
    return f"<STMTTRN><DTPOSTED>202611{day}<TRNAMT>{amount}<FITID>{fitid}<MEMO>{memo}</STMTTRN>"


def test_a_repeated_fitid_keeps_both_rows(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    content = ofx(line("X1", "-10,00"), line("X1", "-20,00"))

    result = upload(api, account_id, content)

    assert result["inserted"] == 2
    assert upload(api, account_id, content + b" ")["inserted"] == 0


def test_a_statement_in_another_currency_is_refused(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    content = ofx(line("E1", "-10,00"), currency="EUR")

    assert upload(api, account_id, content, preview=True)["currency_mismatch"] is True
    response = api.post(
        "/finance/imports",
        data={"account_id": account_id},
        files={"file": ("x.ofx", content, "application/octet-stream")},
        headers=WEB,
    )
    assert response.status_code == 409


def test_the_file_name_does_not_keep_the_account_number(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)

    upload(api, account_id, ofx(line("N1", "-1,00")), name="NU_12345678_01NOV.ofx")

    [item] = api.get("/finance/imports", headers=WEB).json()
    assert item["file_name"] == "NU_****_01NOV.ofx"


def test_an_account_name_with_a_number_is_refused(api: TestClient) -> None:
    sign_up(api)
    body = {"name": "Itau ag 0001 cc 12345-6", "institution": "itau", "opening_date": "2026-11-01"}

    assert api.post("/finance/accounts", json=body, headers=WEB).status_code == 422


def test_one_account_number_per_account_and_it_can_be_cleared(api: TestClient) -> None:
    sign_up(api)
    first = account(api)
    upload(api, first, ofx(line("A1", "-1,00"), account_number="0055555-1"))
    body = {
        "name": "Outra",
        "institution": "itau",
        "opening_date": "2026-11-01",
        "number": "55555-1",  # o mesmo, sem os zeros à esquerda
    }
    assert api.post("/finance/accounts", json=body, headers=WEB).status_code == 409

    clear = {"name": "Conta Inter", "institution": "inter", "opening_date": "2026-11-01"}
    response = api.put(
        f"/finance/accounts/{first}", json={**clear, "clear_number": True}, headers=WEB
    )

    assert response.status_code == 204
    assert accounts(api)["Conta Inter"]["last4"] is None


def test_undoing_the_first_import_forgets_the_account_number(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    result = upload(api, account_id, ofx(line("B1", "-1,00"), account_number="77777-7"))
    assert accounts(api)["Conta Inter"]["last4"] == "7777"

    api.delete(f"/finance/imports/{result['import_id']}", headers=WEB)

    assert accounts(api)["Conta Inter"]["last4"] is None
    other = upload(api, account_id, ofx(line("C1", "-1,00"), account_number="88888-8"))
    assert other["inserted"] == 1


def test_the_other_side_of_a_transfer_goes_back_to_its_rule(api: TestClient) -> None:
    sign_up(api)
    inter, itau = account(api, "Conta Inter"), account(api, "Conta Itaú")
    result = upload(api, inter, ofx(line("S1", "5000,00", "Salario", day="05")))
    teaching = spend(api, itau, "-10.00", "Transferência para Inter", day="02")
    names = categories(api)
    api.post(
        "/finance/rules",
        json={"transaction_id": teaching, "category_id": names["Outros"]},
        headers=WEB,
    )
    partner = spend(api, itau, "-5000.00", "Transferência para Inter", day="05")
    salary = next(t for t in transactions(api) if t["origin"] == "ofx")
    link = {"outgoing": partner, "incoming": salary["id"]}
    assert api.post("/finance/transfers", json=link, headers=WEB).status_code == 201

    api.delete(f"/finance/imports/{result['import_id']}", headers=WEB)

    after = {t["id"]: t for t in transactions(api)}[partner]
    assert (after["transfer_id"], after["category_id"], after["category_source"]) == (
        None,
        names["Outros"],
        "rule",
    )


def test_deleting_an_account_releases_the_other_side_of_its_transfers(api: TestClient) -> None:
    sign_up(api)
    a, b = account(api, "Conta A"), account(api, "Conta B")
    out = spend(api, a, "-300.00", "TED", day="03")
    inn = spend(api, b, "300.00", "TED", day="03")
    api.post("/finance/transfers", json={"outgoing": out, "incoming": inn}, headers=WEB)

    word = {"confirmation": "APAGAR"}
    response = api.request("DELETE", f"/finance/accounts/{a}", json=word, headers=WEB)

    assert response.status_code == 204
    [left] = transactions(api)
    assert left["transfer_id"] is None


def test_an_income_rule_does_not_take_spending(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    names = categories(api)
    pix_in = spend(api, account_id, "100.00", "PIX Fulano")
    api.post(
        "/finance/rules",
        json={"transaction_id": pix_in, "category_id": names["Reembolsos"]},
        headers=WEB,
    )

    pix_out = spend(api, account_id, "-40.00", "PIX Fulano")

    assert {t["id"]: t for t in transactions(api)}[pix_out]["category_id"] is None


def test_a_rule_from_a_description_with_numbers_catches_the_next_ones(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    names = categories(api)
    first = spend(api, account_id, "-23.00", "UBER *TRIP 8812 SAO PAULO")
    api.post(
        "/finance/rules",
        json={"transaction_id": first, "category_id": names["Transporte"]},
        headers=WEB,
    )

    second = spend(api, account_id, "-31.00", "UBER *TRIP 9901 SAO PAULO")

    assert {t["id"]: t for t in transactions(api)}[second]["category_id"] == names["Transporte"]


def test_the_list_needs_a_month(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/finance/transactions", headers=WEB).status_code == 422


def test_the_list_brings_only_the_asked_month(api: TestClient) -> None:
    """A listagem decifra só o mês pedido, nunca o histórico inteiro."""
    sign_up(api)
    account_id = account(api)
    november = spend(api, account_id, "-5.00", "Padaria")
    body = {
        "account_id": account_id,
        "posted_on": "2026-12-01",
        "amount": "-7.00",
        "description": "Farmácia",
    }
    december = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]

    assert [t["id"] for t in transactions(api, month="2026-11")] == [november]
    assert [t["id"] for t in transactions(api, month="2026-12")] == [december]
    assert transactions(api, month="2026-10") == []


def test_a_list_month_outside_the_calendar_is_a_validation_error(api: TestClient) -> None:
    sign_up(api)

    for month in ("2026-13", "2026-00", "1900-02", "2100-01", "26-11"):
        response = api.get("/finance/transactions", params={"month": month}, headers=WEB)
        assert response.status_code == 422, month


def test_another_person_lists_nothing_with_my_filters(api: TestClient) -> None:
    """Isolamento: com a conta e a categoria de A no filtro, B recebe lista vazia."""
    sign_up(api, "ana@example.com")
    account_id = account(api)
    names = categories(api)
    tx = spend(api, account_id, "-5.00", "Café")
    api.patch(
        f"/finance/transactions/{tx}", json={"category_id": names["Alimentação"]}, headers=WEB
    )
    sign_up(api, "bia@example.com")

    assert transactions(api) == []
    assert transactions(api, account_id=account_id) == []
    assert transactions(api, category_id=names["Alimentação"]) == []
    only_loose = {"uncategorized": "true"}
    assert transactions(api, **only_loose) == []


def test_categories_are_unique_ignoring_case_and_the_fallbacks_are_fixed(api: TestClient) -> None:
    sign_up(api)
    names = categories(api)
    account_id = account(api)
    income = spend(api, account_id, "50.00", "Cashback")
    api.patch(
        f"/finance/transactions/{income}", json={"category_id": names["Reembolsos"]}, headers=WEB
    )

    duplicate = {"kind": "expense", "name": "mercado"}
    assert api.post("/finance/categories", json=duplicate, headers=WEB).status_code == 409
    rename = {"name": "Diversos"}
    patch = api.patch(f"/finance/categories/{names['Outros']}", json=rename, headers=WEB)
    assert patch.status_code == 409
    gone = api.delete(f"/finance/categories/{names['Reembolsos']}", headers=WEB)
    assert gone.status_code == 204
    assert transactions(api)[0]["category_id"] == names["Outras receitas"]


def test_another_person_cannot_write_into_my_finance(api: TestClient) -> None:
    """Isolamento das gravações: B não lança, edita, liga nem importa no que é de A."""
    sign_up(api, "ana@example.com")
    a, b = account(api, "Conta A"), account(api, "Conta B")
    out = spend(api, a, "-300.00", "TED", day="03")
    inn = spend(api, b, "300.00", "TED", day="03")
    linked = api.post("/finance/transfers", json={"outgoing": out, "incoming": inn}, headers=WEB)
    group = linked.json()["id"]
    other_out = spend(api, a, "-50.00", "TED 2", day="04")
    other_in = spend(api, b, "50.00", "TED 2", day="04")
    ana_category = categories(api)["Pets"]
    sign_up(api, "bia@example.com")
    bia_account = account(api, "Conta da Bia")
    mine = spend(api, bia_account, "-1.00", "x")

    entry = {"account_id": a, "posted_on": "2026-11-05", "amount": "-1.00", "description": "x"}
    assert api.post("/finance/transactions", json=entry, headers=WEB).status_code == 404
    assert api.put(f"/finance/transactions/{out}", json=entry, headers=WEB).status_code == 404
    pair = {"outgoing": other_out, "incoming": other_in}
    assert api.post("/finance/transfers", json=pair, headers=WEB).status_code == 404
    assert api.delete(f"/finance/transfers/{group}", headers=WEB).status_code == 404
    imported = api.post(
        "/finance/imports",
        data={"account_id": a},
        files={"file": ("x.ofx", V1, "application/octet-stream")},
        headers=WEB,
    )
    assert imported.status_code == 404
    with_category = {**entry, "account_id": bia_account, "category_id": ana_category}
    assert api.post("/finance/transactions", json=with_category, headers=WEB).status_code == 404
    patch = {"category_id": ana_category}
    assert api.patch(f"/finance/transactions/{mine}", json=patch, headers=WEB).status_code == 404
    assert transactions(api, account_id=a) == []

    login(api, "ana@example.com")
    rows = {t["id"]: t for t in transactions(api)}
    assert len(rows) == 4
    assert rows[out]["transfer_id"] == group
    assert rows[other_out]["transfer_id"] is None


def test_exporting_without_finance_writes_nothing(api: TestClient, engine: Engine) -> None:
    sign_up(api)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["finance"]["accounts"] == []
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM finance_categories")) == 0


def test_a_cpf_with_separators_in_the_file_name_is_masked(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)

    upload(api, account_id, ofx(line("M1", "-1,00")), name="extrato_123.456.789-00.ofx")

    [item] = api.get("/finance/imports", headers=WEB).json()
    assert item["file_name"] == "extrato_****.ofx"


def test_undoing_an_import_keeps_a_number_changed_afterwards(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    result = upload(api, account_id, ofx(line("K1", "-1,00"), account_number="11111-1"))
    body = {
        "name": "Conta Inter",
        "institution": "inter",
        "opening_date": "2026-11-01",
        "number": "22222-2",
    }
    assert api.put(f"/finance/accounts/{account_id}", json=body, headers=WEB).status_code == 204

    api.delete(f"/finance/imports/{result['import_id']}", headers=WEB)

    assert accounts(api)["Conta Inter"]["last4"] == "2222"


def test_another_person_reads_nothing_of_my_summary(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    a, b = account(api, "Conta A"), account(api, "Conta B")
    spend(api, a, "-300.00", "TED da Ana", day="03")
    spend(api, b, "300.00", "TED da Ana", day="03")
    sign_up(api, "bia@example.com")

    summary = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()
    suggestions = api.get("/finance/transfers/suggestions", headers=WEB).json()
    names = api.get("/finance/categories", headers=WEB).json()

    assert (summary["accounts"], summary["totals"], summary["transfer_suggestions"]) == ([], [], 0)
    assert summary["trend"] == []
    assert suggestions == []
    assert "TED da Ana" not in str(names)
    # Com conta própria, a série de Bia vem zerada: nada da Ana aparece nos números.
    account(api, "Conta da Bia")
    mine = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()
    assert {(p["income"], p["expense"]) for p in mine["trend"]} == {("0.00", "0.00")}
    assert len(mine["trend"]) == 6


def test_deleting_a_rule_keeps_what_another_rule_catches(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    names = categories(api)
    broad = spend(api, account_id, "-10.00", "MERCADO")
    narrow = spend(api, account_id, "-12.00", "MERCADO LIVRE")
    api.post(
        "/finance/rules",
        json={"transaction_id": broad, "category_id": names["Mercado"]},
        headers=WEB,
    )
    api.post(
        "/finance/rules",
        json={"transaction_id": narrow, "category_id": names["Compras"]},
        headers=WEB,
    )
    later = spend(api, account_id, "-15.00", "MERCADO LIVRE")
    rules = {r["pattern"]: r["id"] for r in api.get("/finance/rules", headers=WEB).json()}

    api.delete(f"/finance/rules/{rules['MERCADO LIVRE']}", headers=WEB)

    assert {t["id"]: t for t in transactions(api)}[later]["category_id"] == names["Mercado"]


def test_paying_for_someone_and_being_paid_back_nets_out(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    others = categories(api)["Para terceiros (a receber)"]
    bought = spend(api, bank, "-200.00", "Mercado para a mãe", day="05")
    paid_back = spend(api, bank, "150.00", "Pix da mãe", day="06")
    for tx in (bought, paid_back):
        api.patch(f"/finance/transactions/{tx}", json={"category_id": others}, headers=WEB)

    totals = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()["totals"]

    # Ainda devem 50: conta como gasto da categoria; o reembolso não vira receita.
    mine = [t for t in totals if t["category_id"] == others]
    assert [(t["kind"], t["total"]) for t in mine] == [("expense", "50.00")]
    assert all(t["kind"] != "income" for t in totals)


def test_paying_for_others_stays_out_of_the_monthly_series(api: TestClient) -> None:
    """Decisão D1: "Para terceiros" não é gasto seu. A série dos 6 meses (base do gasto
    médio, da taxa de poupança e da reserva em meses) deixa a categoria de fora, também o
    reembolso que chega no mês seguinte; o total da categoria no mês continua."""
    sign_up(api)
    bank = account(api)
    names = categories(api)
    others = names["Para terceiros (a receber)"]
    for amount, memo, category in [
        ("-200.00", "Mercado para a mãe", others),
        ("-100.00", "Mercado", names["Mercado"]),
        ("1000.00", "Salário", names["Salário"]),
    ]:
        tx = spend(api, bank, amount, memo)
        api.patch(f"/finance/transactions/{tx}", json={"category_id": category}, headers=WEB)
    body = {
        "account_id": bank,
        "posted_on": "2026-12-02",
        "amount": "200.00",
        "description": "Pix da mãe",
    }
    back = api.post("/finance/transactions", json=body, headers=WEB).json()["id"]
    api.patch(f"/finance/transactions/{back}", json={"category_id": others}, headers=WEB)

    summary = api.get("/finance/summary", params={"month": "2026-12"}, headers=WEB).json()
    november = api.get("/finance/summary", params={"month": "2026-11"}, headers=WEB).json()

    flows = {p["month"]: (p["income"], p["expense"]) for p in summary["trend"]}
    assert flows["2026-11"] == ("1000.00", "100.00")
    assert flows["2026-12"] == ("0.00", "0.00")
    # O resumo do mês ainda mostra a categoria (o que saiu por alguém em novembro).
    assert [t["total"] for t in november["totals"] if t["category_id"] == others] == ["200.00"]
    assert summary["owed"] == "0.00"


def test_what_others_still_owe_adds_every_month_and_is_never_negative(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    others = categories(api)["Para terceiros (a receber)"]

    def owed() -> str:
        found = api.get("/finance/summary", params={"month": "2026-12"}, headers=WEB)
        return str(found.json()["owed"])

    def mark(tx: str) -> None:
        api.patch(f"/finance/transactions/{tx}", json={"category_id": others}, headers=WEB)

    assert owed() == "0.00"
    mark(spend(api, bank, "-200.00", "Mercado para a mãe", day="05"))
    mark(spend(api, bank, "50.00", "Pix da mãe", day="06"))
    assert owed() == "150.00"  # lançado em novembro, ainda devido em dezembro
    mark(spend(api, bank, "400.00", "Pix a mais", day="07"))
    assert owed() == "0.00"
    sign_up(api, "bia@example.com")
    assert owed() == "0.00"


def test_undoing_an_import_brings_back_the_bank_balance_of_the_ones_left(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)

    def with_balance(fitid: str, balance: str, day: str) -> bytes:
        ledger = f"<LEDGERBAL><BALAMT>{balance}<DTASOF>202611{day}</LEDGERBAL>"
        return ofx(line(fitid, "-1.00")).replace(b"</STMTRS>", ledger.encode() + b"</STMTRS>")

    def shown() -> tuple[object, object]:
        item = accounts(api)["Conta Inter"]
        return item["bank_balance"], item["bank_balance_date"]

    first = upload(api, bank, with_balance("A1", "500.00", "10"))["import_id"]
    second = upload(api, bank, with_balance("A2", "900.00", "20"))["import_id"]
    assert shown() == ("900.00", "2026-11-20")

    assert api.delete(f"/finance/imports/{second}", headers=WEB).status_code == 204
    assert shown() == ("500.00", "2026-11-10")
    assert api.delete(f"/finance/imports/{first}", headers=WEB).status_code == 204
    assert shown() == (None, None)


def test_the_same_ofx_twice_adds_no_row_nor_import(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api, opening="0.00")
    upload(api, account_id, V1)

    again = upload(api, account_id, V1)

    assert (again["inserted"], again["already_imported"]) == (0, True)
    assert len(transactions(api)) == 4
    assert len(api.get("/finance/imports", headers=WEB).json()) == 1
    assert accounts(api)["Conta Inter"]["balance"] == "3708.20"


def test_the_same_ofx_in_another_persons_account_does_not_cross(api: TestClient) -> None:
    """O mesmo arquivo na conta de outra pessoa entra inteiro para ela (o "já importado"
    e os lançamentos conhecidos são por pessoa) e nada muda na da primeira."""
    sign_up(api, "ana@example.com")
    upload(api, account(api, opening="0.00"), V1)
    sign_up(api, "bia@example.com")
    bia_account = account(api, "Conta da Bia", opening="0.00")

    result = upload(api, bia_account, V1)

    assert (result["inserted"], result["already_imported"]) == (4, False)
    assert len(transactions(api)) == 4
    assert list(accounts(api)) == ["Conta da Bia"]
    login(api, "ana@example.com")
    assert len(transactions(api)) == 4
    assert len(api.get("/finance/imports", headers=WEB).json()) == 1
    assert accounts(api)["Conta Inter"]["balance"] == "3708.20"


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"<OFX></OFX>",
        V1[: V1.upper().find(b"<STMTTRN>")],  # cortado antes do primeiro lançamento
    ],
    ids=["empty", "no-statement", "truncated-before-rows"],
)
def test_an_empty_or_truncated_ofx_is_a_clear_error(api: TestClient, content: bytes) -> None:
    sign_up(api)
    account_id = account(api)

    response = api.post(
        "/finance/imports",
        data={"account_id": account_id},
        files={"file": ("x.ofx", content, "application/octet-stream")},
        headers=WEB,
    )

    assert response.status_code == 422
    assert response.json()["detail"]
    assert transactions(api) == []


def test_an_ofx_truncated_mid_row_keeps_only_the_complete_rows(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api, opening="0.00")
    upper = V1.upper()
    rows = [i for i in range(len(upper)) if upper.startswith(b"<STMTTRN>", i)]

    result = upload(api, account_id, V1[: rows[3] + 20])  # corta no meio do 4º lançamento

    assert (result["inserted"], len(transactions(api))) == (3, 3)
