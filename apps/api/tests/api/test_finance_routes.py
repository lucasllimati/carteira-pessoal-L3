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
    return api.get("/finance/transactions", params=query, headers=WEB).json()  # type: ignore[no-any-return]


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


def test_default_categories_and_deleting_moves_to_the_fallback(api: TestClient) -> None:
    sign_up(api)
    account_id = account(api)
    names = categories(api)
    assert len(names) == 19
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
    body = {"category_id": names["Alimentação"], "apply_to_similar": True}

    result = api.patch(f"/finance/transactions/{bakery[0]['id']}", json=body, headers=WEB).json()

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
        api.patch(f"/finance/transactions/{item['id']}", json=note, headers=WEB).status_code == 200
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


def test_finance_belongs_to_its_owner(api: TestClient) -> None:
    """Isolamento: B não vê nem mexe em nada de A (404), nem importa na conta de A."""
    sign_up(api, "ana@example.com")
    account_id = account(api)
    result = upload(api, account_id, V1)
    tx = spend(api, account_id, "-5.00", "Café")
    names = categories(api)
    api.patch(
        f"/finance/transactions/{tx}",
        json={"category_id": names["Alimentação"], "apply_to_similar": True},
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

    body = api.get("/account/export", headers=WEB).json()

    assert body["version"] == 15
    finance = body["finance"]
    assert [a["name"] for a in finance["accounts"]] == ["Conta Inter"]
    assert finance["accounts"][0]["last4"] == "3456"
    assert "number_mac" not in finance["accounts"][0]
    assert len(finance["transactions"]) == 4
    assert "PIX ENVIADO - Pessoa Fictícia" in {t["description"] for t in finance["transactions"]}
    assert all("dedupe_key" not in t for t in finance["transactions"])
    assert len(finance["imports"]) == 1
