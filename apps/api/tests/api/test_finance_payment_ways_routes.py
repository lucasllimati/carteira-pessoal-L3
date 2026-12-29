"""Por onde saiu o dinheiro do mês: formas, cartões, investido e isolamento."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, flow, sign_up, spend

pytestmark = pytest.mark.integration


def ways(api: TestClient, month: str = "2026-12") -> Any:
    return api.get(f"/finance/payment-ways?month={month}", headers=WEB).json()


def test_the_ways_add_up_to_the_month_and_savings_stay_apart(api: TestClient) -> None:
    account = sign_up(api)
    made = api.post(
        "/finance/accounts",
        json={
            "name": "Azul",
            "institution": "nubank",
            "opening_date": "2026-01-01",
            "kind": "credit_card",
            "currency": "BRL",
            "closing_day": 8,
            "due_day": 15,
        },
        headers=WEB,
    )
    card = made.json()["id"]
    assert ways(api) == {"spent": [], "saved": []}
    day = "2026-12-10"
    spend(api, card, "-30.00", "Loja - Parcela 02/10", "Lazer", day=day)
    spend(api, card, "-70.00", "Livro", "Lazer", day=day)
    spend(api, card, "-9.00", "Outro mes", "Lazer", day="2026-11-10")
    spend(api, account, "-50.00", "Pix enviado Mercado", "Mercado", day=day)
    spend(api, account, "10.00", "Pix devolvido", "Mercado", day=day)  # estorno abate
    spend(api, account, "900.00", "Pix recebido", "Salário", day=day)
    body = {"name": "Investimentos", "kind": "expense"}
    away = api.post("/finance/categories", json=body, headers=WEB).json()["id"]
    api.put(f"/finance/categories/{away}/neutral", json={"neutral": True}, headers=WEB)
    spend(api, account, "-200.00", "Aporte", "Investimentos", day=day)
    spend(api, account, "80.00", "Resgate", "Investimentos", day=day)

    found = ways(api)
    rows = {(w["way"], w["account_id"]): w for w in found["spent"]}
    assert rows["card", card]["total"] == "100.00"
    assert (rows["card", card]["installments"], rows["card", card]["count"]) == ("30.00", 2)
    assert rows["pix", account]["total"] == "40.00"
    assert len(rows) == 2
    assert flow(api, "2026-12")[1] == "140.00"  # a soma é o gasto do Resumo
    assert [(s["saved"], s["returned"]) for s in found["saved"]] == [("200.00", "80.00")]


def test_the_person_says_how_it_was_paid(api: TestClient) -> None:
    account = sign_up(api)
    day = "2026-12-10"
    one = spend(api, account, "-50.00", "Pagamento efetuado|LOJA", "Mercado", day=day)
    two = spend(api, account, "-30.00", "Pagamento efetuado|ESCOLA", "Mercado", day=day)

    def put(ids: list[str], way: str | None) -> int:
        body = {"ids": ids, "way": way}
        return api.put("/finance/payment-ways", json=body, headers=WEB).status_code

    def seen() -> dict[str, str]:
        return {w["way"]: w["total"] for w in ways(api)["spent"]}

    assert seen() == {"other": "80.00"}
    assert put([one, two], "boleto") == 204
    assert seen() == {"boleto": "80.00"}
    assert ways(api)["spent"][0]["entries"][0]["chosen"] == "boleto"
    assert put([two], None) == 204
    assert seen() == {"boleto": "50.00", "other": "30.00"}
    assert flow(api, "2026-12")[1] == "80.00"  # a forma não muda o gasto

    def edit(**extra: str) -> int:
        return api.put(f"/finance/entries/{two}", json=extra, headers=WEB).status_code

    assert edit(paid_with="pix") == 204
    assert edit() == 204  # sem o campo, fica como está
    assert "pix" in seen()
    assert edit(paid_with="auto") == 204
    assert "pix" not in seen()
    assert put([one], "card") == 422
    assert put([one, account], "pix") == 404

    sign_up(api, "outra@example.com")
    assert put([one], "pix") == 404


def test_money_sent_to_the_broker_is_invested(api: TestClient) -> None:
    account = sign_up(api)

    def another(name: str, institution: str) -> str:
        body = {
            "name": name,
            "institution": institution,
            "kind": "checking",
            "currency": "BRL",
            "opening_balance": "0.00",
            "opening_date": "2026-01-01",
        }
        found: str = api.post("/finance/accounts", json=body, headers=WEB).json()["id"]
        return found

    def move(source: str, target: str, value: str, day: str, arrives: str) -> None:
        out = spend(api, source, f"-{value}", "Transferencia", None, day=day)
        inn = spend(api, target, value, "Transferencia", None, day=arrives)
        body = {"outgoing": out, "incoming": inn}
        linked = api.post("/finance/transfers", json=body, headers=WEB)
        assert linked.status_code == 201, linked.text

    broker, other, bank = another("Corretora", "rico"), another("XP", "xp"), another("B", "inter")
    move(account, broker, "700.00", "2026-12-30", "2027-01-02")  # chega no mês seguinte
    move(broker, account, "50.00", "2026-12-11", "2026-12-11")
    move(account, bank, "90.00", "2026-12-12", "2026-12-12")  # entre bancos: não é investir
    move(broker, other, "40.00", "2026-12-13", "2026-12-13")  # já estava investido
    assert ways(api) == {
        "spent": [],
        "saved": [
            {"account_id": broker, "category_id": None, "saved": "700.00", "returned": "50.00"}
        ],
    }
    assert ways(api, "2027-01")["saved"] == []
    moved = api.get("/finance/moved?month=2026-12", headers=WEB).json()
    assert (moved["total_stored"], moved["total_taken"]) == ("700.00", "50.00")
    assert moved["categories"] == [
        {
            "category_id": None,
            "account_id": broker,
            "stored": "700.00",
            "taken": "50.00",
            "count": 2,
        }
    ]


def test_the_same_text_learns_the_way(api: TestClient) -> None:
    account = sign_up(api)
    one = spend(api, account, "-50.00", "Pagamento efetuado|ESCOLA 11", "Mercado", day="2026-11-10")
    spend(api, account, "-50.00", "Pagamento efetuado|ESCOLA 12", "Mercado", day="2026-12-10")
    spend(api, account, "-20.00", "Pagamento efetuado|LOJA", "Mercado", day="2026-12-10")
    body = {"ids": [one], "way": "boleto"}
    assert api.put("/finance/payment-ways", json=body, headers=WEB).status_code == 204
    found = {w["way"]: w for w in ways(api)["spent"]}
    assert {way: w["total"] for way, w in found.items()} == {"boleto": "50.00", "other": "20.00"}
    [school] = found["boleto"]["entries"]
    assert (school["chosen"], school["learned"]) == (None, True)


def test_the_way_of_each_entry_for_the_table_and_several_at_once(api: TestClient) -> None:
    account = sign_up(api)
    day = "2026-12-10"
    pix = spend(api, account, "-50.00", "Pix enviado Feira", "Mercado", day=day)
    shop = spend(api, account, "-30.00", "LOJA", "Mercado", day=day)
    old = spend(api, account, "-10.00", "Pix enviado Bar", "Lazer", day="2026-03-10")

    def seen(query: str = "month=2026-12") -> dict[str, str]:
        found = api.get(f"/finance/entry-ways?{query}", headers=WEB).json()
        return {row["transaction_id"]: row["way"] for row in found}

    def put(path: str, body: Any) -> int:
        return api.put(f"/finance/entries/{path}", json=body, headers=WEB).status_code

    assert seen() == {pix: "pix", shop: "other"}
    assert old in seen("month=2026-12&whole_year=true")
    assert put("several", {"ids": [pix, shop], "paid_with": "boleto"}) == 204
    assert seen() == {pix: "boleto", shop: "boleto"}
    assert put("several", {"ids": [pix, shop], "paid_with": "auto"}) == 204
    assert seen() == {pix: "pix", shop: "other"}
    assert put("several", {"ids": [pix], "paid_with": "card"}) == 422

    row = api.get(f"/finance/entries/{shop}", headers=WEB).json()["transaction"]
    names = ("id", "category_id", "category_source", "subcategory_id", "is_fixed", "reconciled")
    fields = {key: row[key] for key in (*names, "tags", "title")}
    assert put("fields", {"items": [{**fields, "paid_with": "debit"}]}) == 204
    assert put("fields", {"items": [fields]}) == 204  # sem dizer, fica como está
    assert seen()[shop] == "debit"

    sign_up(api, "outra@example.com")
    assert seen() == {}
    assert put("several", {"ids": [shop], "paid_with": "pix"}) == 404
