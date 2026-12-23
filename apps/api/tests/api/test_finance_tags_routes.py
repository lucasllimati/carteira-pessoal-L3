"""Etiquetas e conferência dos lançamentos: gravar, somar por ano, exportar, isolamento."""

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient) -> str:
    body = {"name": "Conta", "institution": "inter", "opening_date": "2026-01-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def transaction(api: TestClient, account_id: str, day: str, amount: str) -> str:
    body = {"account_id": account_id, "posted_on": day, "amount": amount, "description": "Compra"}
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def mark(api: TestClient, tx: str, tags: list[str], reconciled: bool = False) -> int:
    body = {"tags": tags, "reconciled": reconciled}
    return api.put(f"/finance/transactions/{tx}/marks", json=body, headers=WEB).status_code


def month(api: TestClient, value: str) -> list[dict[str, object]]:
    path = f"/finance/transactions?month={value}"
    return api.get(path, headers=WEB).json()  # type: ignore[no-any-return]


def test_tags_are_cleaned_saved_and_kept_when_the_transaction_changes(api: TestClient) -> None:
    sign_up(api)
    acc = account(api)
    tx = transaction(api, acc, "2026-03-10", "-100.00")

    assert mark(api, tx, ["  Viagem  SP ", "viagem sp", "Saúde"], reconciled=True) == 204
    edit = {"account_id": acc, "posted_on": "2026-03-11", "amount": "-90.00", "description": "X"}
    assert api.put(f"/finance/transactions/{tx}", json=edit, headers=WEB).status_code == 204

    [item] = month(api, "2026-03")
    assert (item["tags"], item["reconciled"]) == (["Viagem SP", "Saúde"], True)


@pytest.mark.parametrize(
    "tags",
    [[""], ["x" * 25], ["a", "b", "c", "d", "e", "f"], ["conta 12345-6"], ["123.456.789-09"]],
)
def test_bad_tags_are_refused(api: TestClient, tags: list[str]) -> None:
    sign_up(api)
    tx = transaction(api, account(api), "2026-03-10", "-1.00")

    assert mark(api, tx, tags) == 422


def test_totals_by_tag_add_the_whole_year(api: TestClient) -> None:
    sign_up(api)
    acc = account(api)
    mark(api, transaction(api, acc, "2026-01-10", "-100.10"), ["Saúde"])
    mark(api, transaction(api, acc, "2026-12-31", "-200.20"), ["saúde", "Viagem"])
    mark(api, transaction(api, acc, "2026-06-01", "50.00"), ["Saúde"])
    mark(api, transaction(api, acc, "2027-01-01", "-999.00"), ["Saúde"])

    totals = api.get("/finance/tags?year=2026", headers=WEB).json()

    assert totals == [
        {"tag": "Saúde", "currency": "BRL", "spent": "300.30", "received": "50.00", "count": 3},
        {"tag": "Viagem", "currency": "BRL", "spent": "200.20", "received": "0.00", "count": 1},
    ]
    assert api.get("/finance/tags?year=1900", headers=WEB).status_code == 422


def test_another_person_cannot_mark_or_read_mine(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    tx = transaction(api, account(api), "2026-03-10", "-100.00")
    mark(api, tx, ["Viagem"])
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    sign_up(api, "bia@example.com")

    assert mark(api, tx, ["minha"]) == 404
    assert mark(api, str(uuid.uuid4()), []) == 404
    assert api.get("/finance/tags?year=2026", headers=WEB).json() == []
    assert export["finance"]["transactions"][0]["tags"] == ["Viagem"]


def test_marks_need_the_web_client_header(api: TestClient) -> None:
    sign_up(api)
    tx = transaction(api, account(api), "2026-03-10", "-1.00")

    response = api.put(f"/finance/transactions/{tx}/marks", json={"tags": []})

    assert response.status_code == 403


def test_marking_leaves_a_trail_without_the_tags(api: TestClient) -> None:
    sign_up(api)
    tx = transaction(api, account(api), "2026-03-10", "-10.00")

    assert mark(api, tx, ["segredo"]) == 204

    events = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "activity"
    ]
    found = [e for e in events if e["action"] == "finance.transaction_marked"]
    assert len(found) == 1
    assert "segredo" not in str(found)
