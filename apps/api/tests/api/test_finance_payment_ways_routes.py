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
