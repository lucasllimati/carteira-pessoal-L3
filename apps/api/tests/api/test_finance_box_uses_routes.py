"""Pago com a caixinha, guardado mês a mês, categoria sugerida e nome próprio."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_finance_reconciliation_routes import MONTH, PASSWORD, URL, WEB, flow, sign_up, spend

pytestmark = pytest.mark.integration

USES = f"/finance/box-uses?month={MONTH}"


def uses(api: TestClient) -> Any:
    found = api.get(USES, headers=WEB)
    assert found.status_code == 200, found.text
    return found.json()


def put(api: TestClient, withdrawal: str, *expenses: str) -> int:
    body = {"expense_ids": list(expenses)}
    return api.put(f"/finance/box-uses/{withdrawal}", json=body, headers=WEB).status_code


def test_the_withdrawal_and_what_it_paid(api: TestClient) -> None:
    account = sign_up(api)
    taken = spend(api, account, "300.00", "Resgate RDB")
    a = spend(api, account, "-120.35", "Feira", "Mercado")
    b = spend(api, account, "-179.65", "Posto", "Transporte", day="2026-11-11")
    spend(api, account, "-300.00", "Aplicação RDB")
    before = flow(api)

    [item] = uses(api)["items"]
    assert item["suggested"] is True
    assert {e["id"] for e in item["expenses"]} == {a, b}
    assert uses(api)["covered"] == "0.00"

    assert put(api, taken, a, b) == 204
    found = uses(api)
    assert found["items"][0]["suggested"] is False
    assert found["covered"] == "300.00"
    assert flow(api) == before  # só conta de onde veio: nenhum total muda
    assert (
        len(
            api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()["finance"][
                "box_uses"
            ]
        )
        == 2
    )

    options = api.get(f"/finance/box-uses/{taken}/options", headers=WEB).json()
    assert {o["id"] for o in options} == {a, b}  # o que foi guardado não é compra
    assert put(api, taken) == 204
    assert uses(api)["covered"] == "0.00"


def test_what_cannot_be_paid_by_a_withdrawal(api: TestClient) -> None:
    account = sign_up(api)
    taken = spend(api, account, "40.00", "Resgate RDB")
    other = spend(api, account, "40.00", "Resgate RDB", day="2026-11-12")
    cut = spend(api, account, "-40.00", "Barbeiro")
    income = spend(api, account, "50.00", "Pix")
    assert put(api, taken, cut) == 204
    assert put(api, other, cut) == 409  # já é de outro resgate
    assert put(api, taken, income) == 409
    assert put(api, income, cut) == 409  # não é resgate
    assert put(api, taken, str(uuid.uuid4())) == 404


def test_stored_and_taken_month_by_month(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-500.00", "Aplicação RDB", day="2026-10-05")
    spend(api, account, "-300.00", "Aplicação RDB")
    spend(api, account, "100.00", "Resgate RDB")
    spend(api, account, "-30.00", "Feira", "Mercado")
    body = {"patterns": ["APLICACAO RDB", "RESGATE RDB"]}
    assert api.post("/finance/savings", json=body, headers=WEB).status_code == 200

    found = api.get(f"/finance/moved?month={MONTH}", headers=WEB).json()
    assert len(found["months"]) == 12
    assert found["months"][-1] == {"month": MONTH, "stored": "300.00", "taken": "100.00"}
    assert (found["total_stored"], found["total_taken"]) == ("800.00", "100.00")
    assert [(c["stored"], c["taken"]) for c in found["categories"]] == [
        ("300.00", "0.00"),
        ("0.00", "100.00"),
    ]


def guesses(api: TestClient) -> dict[str, Any]:
    found = api.get(URL, headers=WEB).json()["guesses"]
    return {g["transaction_id"]: g for g in found}


def accept(api: TestClient, *items: tuple[str, str]) -> int:
    body = {"items": [{"transaction_id": t, "kind": "expense", "name": n} for t, n in items]}
    return api.post("/finance/reconciliation/guesses", json=body, headers=WEB).status_code


def test_the_category_by_habit_or_by_word(api: TestClient) -> None:
    account = sign_up(api)
    spend(api, account, "-20.00", "Banca do Zé", "Lazer", day="2026-10-20")
    habit = spend(api, account, "-25.00", "Banca do Zé")
    word = spend(api, account, "-90.00", "Drogaria Exemplo")
    nothing = spend(api, account, "-10.00", "Fulana de Tal")
    # Sem a categoria: aceitar cria a que falta, só se o app a conhece.
    barber = spend(api, account, "-40.00", "Jose Barbeiro")
    mine = {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}
    gone = f"/finance/categories/{mine['Cuidados pessoais']}"
    assert api.delete(gone, headers=WEB).status_code == 204

    found = guesses(api)
    assert (found[habit]["name"], found[habit]["source"]) == ("Lazer", "history")
    assert (found[word]["name"], found[word]["source"]) == ("Saúde", "word")
    assert (found[barber]["name"], found[barber]["category_id"]) == ("Cuidados pessoais", None)
    assert nothing not in found

    assert accept(api, (habit, "Lazer"), (word, "Saúde"), (barber, "Cuidados pessoais")) == 204
    assert guesses(api) == {}
    assert accept(api, (habit, "Lazer")) == 409  # já resolvido
    assert accept(api, (nothing, "Inventada")) == 404


def test_a_name_of_my_own_keeps_the_bank_text(api: TestClient, engine: Engine) -> None:
    account = sign_up(api)
    bought = spend(api, account, "-350.00", "Amazon", "Compras")
    url = f"/finance/transactions/{bought}/title"
    assert api.put(url, json={"title": "  Aspirador  novo "}, headers=WEB).status_code == 204

    def item() -> Any:
        return api.get(f"/finance/transactions?month={MONTH}", headers=WEB).json()[0]

    assert (item()["title"], item()["description"]) == ("Aspirador novo", "Amazon")
    with engine.connect() as connection:
        raw = connection.scalar(text("SELECT title FROM finance_transactions"))
    assert b"Aspirador" not in bytes(raw)
    income = spend(api, account, "350.00", "Pix Bia")
    search = f"/finance/reconciliation/{income}/matches?search=aspirador"
    assert len(api.get(search, headers=WEB).json()["items"]) == 1

    assert api.put(url, json={"title": ""}, headers=WEB).status_code == 204
    assert item()["title"] is None
    assert api.put(url, json={"title": "x" * 81}, headers=WEB).status_code == 422


def test_another_person_changes_nothing(api: TestClient) -> None:
    account = sign_up(api)
    taken = spend(api, account, "40.00", "Resgate RDB")
    cut = spend(api, account, "-40.00", "Drogaria")
    assert put(api, taken, cut) == 204
    mine = spend_as_bia(api)

    assert uses(api) == {"items": [], "covered": "0.00"}
    assert put(api, taken) == 404
    assert put(api, mine, cut) == 404
    assert api.get(f"/finance/box-uses/{taken}/options", headers=WEB).status_code == 404
    assert accept(api, (cut, "Saúde")) == 404
    title = {"title": "x"}
    url = f"/finance/transactions/{cut}/title"
    assert api.put(url, json=title, headers=WEB).status_code == 404
    assert api.get(f"/finance/moved?month={MONTH}", headers=WEB).json()["total_taken"] == "0.00"


def spend_as_bia(api: TestClient) -> str:
    return spend(api, sign_up(api, "bia@example.com"), "40.00", "Resgate RDB", day="2026-10-10")
