"""O lançamento novo escrito numa frase, com o que a pessoa já tem."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from test_finance_reconciliation_routes import WEB, sign_up, spend

pytestmark = pytest.mark.integration


def read(api: TestClient, text: str) -> Any:
    found = api.post("/finance/entries/phrase", json={"text": text}, headers=WEB)
    assert found.status_code == 200, found.text
    return found.json()


def add_account(api: TestClient, name: str, kind: str = "checking", bank: str = "nubank") -> str:
    body: dict[str, Any] = {
        "name": name,
        "institution": bank,
        "opening_date": "2026-01-01",
        "kind": kind,
        "currency": "BRL",
    }
    if kind == "credit_card":
        body |= {"closing_day": 8, "due_day": 15}
    made = api.post("/finance/accounts", json=body, headers=WEB)
    assert made.status_code == 201, made.text
    return str(made.json()["id"])


def test_the_last_one_teaches_and_nothing_is_saved(api: TestClient) -> None:
    account = sign_up(api)
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    old = (today - timedelta(days=20)).isoformat()
    spend(api, account, "-79.90", "Internet fibra 11", "Lazer", day=old)

    found = read(api, "internet fibra")
    assert (found["name"], found["amount"], found["amount_from_last"]) == (
        "Internet fibra",
        "79.90",
        True,
    )
    assert found["last"]["description"] == "Internet fibra 11"
    assert found["category_id"] == found["last"]["category_id"]
    assert found["similar"] is None  # faz 20 dias

    again = read(api, "internet fibra 85")
    assert (again["amount"], again["amount_from_last"]) == ("85.00", False)
    month = old[:7]
    listed = api.get(f"/finance/transactions?month={month}", headers=WEB).json()
    assert len(listed) == 1


def test_the_account_comes_from_the_words(api: TestClient) -> None:
    sign_up(api)
    card = add_account(api, "Cartão Roxo", "credit_card")
    blue = add_account(api, "Conta Azul", bank="inter")

    assert read(api, "tênis 300 em 3x")["account_id"] == card  # só há um cartão
    found = read(api, "tênis 3x de 100 no roxo")
    assert (found["account_id"], found["amount"], found["installments"]) == (card, "300.00", 3)
    assert (found["name"], found["paid_with"]) == ("Tênis", None)
    paid = read(api, "escola 500 no pix da azul")
    assert (paid["account_id"], paid["paid_with"], paid["name"]) == (blue, "pix", "Escola")
    # Entre duas contas, sem dizer qual, o app não escolhe.
    assert read(api, "escola 500 no pix")["account_id"] is None


def test_the_category_by_name_or_known_word(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-1.00", "Teste", "Mercado")
    names = {c["id"]: c["name"] for c in api.get("/finance/categories", headers=WEB).json()}
    assert names[read(api, "mercado 120")["category_id"]] == "Mercado"
    assert names[read(api, "supermercado 120")["category_id"]] == "Mercado"
    assert read(api, "coisa sem nome conhecido 10")["category_id"] is None


def test_it_warns_about_a_similar_one(api: TestClient) -> None:
    account = sign_up(api)
    today = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    near = spend(
        api, account, "-45.00", "PAG*LOJA", "Lazer", day=(today - timedelta(days=2)).isoformat()
    )
    assert read(api, "presente 45")["similar"]["id"] == near
    assert read(api, "recebi 45 de presente")["similar"] is None  # entrada não é saída
    assert read(api, "presente 45,01")["similar"] is None


def test_other_people_see_nothing_and_the_text_has_a_limit(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-79.90", "Internet fibra", "Lazer")
    sign_up(api, "outra@example.com")
    found = read(api, "internet fibra")
    assert (found["last"], found["similar"], found["amount"]) == (None, None, None)
    for text in ("", "a" * 121):
        body = {"text": text}
        assert api.post("/finance/entries/phrase", json=body, headers=WEB).status_code == 422
