"""Lembrete num lançamento e as pessoas ligadas a ele: sem mudar nenhum total."""

import pytest
from fastapi.testclient import TestClient
from test_finance_entries_routes import base, create, read, save
from test_finance_reconciliation_routes import PASSWORD, WEB, flow, sign_up

pytestmark = pytest.mark.integration


def listed(api: TestClient) -> list[tuple[str, str | None]]:
    found = api.get("/finance/reminders", headers=WEB).json()
    return [(t["reminder"], t["reminder_on"]) for t in found]


def test_a_reminder_stays_until_solved_and_changes_no_total(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(
        api,
        {
            "base": base(account, "-100.00"),
            "reminder": {"text": " Dividir  com a Bia ", "on": "2027-01-05"},
        },
    )
    old = create(api, {"base": base(account, "-20.00")})
    before = flow(api)
    path = f"/finance/reminders/{old}"
    assert api.put(path, json={"text": "Decidir"}, headers=WEB).status_code == 204

    assert listed(api) == [("Dividir com a Bia", "2027-01-05"), ("Decidir", None)]
    assert flow(api) == before

    # Salvar o resto do lançamento não mexe no lembrete; mandar vazio tira.
    assert save(api, entry, note="outra coisa").status_code == 204
    assert read(api, entry)["transaction"]["reminder"] == "Dividir com a Bia"
    assert save(api, entry, reminder={"text": "", "on": None}).status_code == 204
    assert api.delete(path, headers=WEB).status_code == 204
    assert listed(api) == []


def test_related_people_are_only_a_mark(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(
        api, {"base": base(account, "-100.00"), "related": ["Bia", " bia ", "Caio  Souza", ""]}
    )
    assert read(api, entry)["transaction"]["related"] == ["Bia", "Caio Souza"]
    assert api.get("/finance/receivables", headers=WEB).json()["open"] == []
    assert flow(api) == ("0.00", "100.00")
    assert api.get("/finance/reminders/people", headers=WEB).json() == ["Bia", "Caio Souza"]

    assert save(api, entry, note="x").status_code == 204
    assert read(api, entry)["transaction"]["related"] == ["Bia", "Caio Souza"]
    assert save(api, entry, related=[]).status_code == 204
    assert read(api, entry)["transaction"]["related"] == []


def test_names_come_from_who_owes_and_who_is_owed(api: TestClient) -> None:
    account = sign_up(api)
    people = [{"who": "Dora", "amount": "40.00", "remind_on": "2026-12-01"}]
    create(api, {"base": base(account, "-100.00"), "people": people})
    body = {"who": "Ana", "amount": "10.00"}
    assert api.post("/finance/payables", json=body, headers=WEB).status_code == 201
    assert api.get("/finance/reminders/people", headers=WEB).json() == ["Ana", "Dora"]


def test_limits_and_export(api: TestClient) -> None:
    account = sign_up(api)
    entry = create(
        api,
        {"base": base(account, "-1.00"), "reminder": {"text": "Rever"}, "related": ["Bia"]},
    )
    path = f"/finance/reminders/{entry}"
    for wrong in ({"text": ""}, {"text": "x" * 121}, {"text": "x", "on": "1900-01-01"}):
        assert api.put(path, json=wrong, headers=WEB).status_code == 422
    assert save(api, entry, related=[f"P{i}" for i in range(11)]).status_code == 422
    [saved] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "finance"
    ]["transactions"]
    assert (saved["reminder"], saved["reminder_on"], saved["related"]) == ("Rever", None, ["Bia"])


def test_someone_elses_entry_is_not_found(api: TestClient) -> None:
    entry = create(api, {"base": base(sign_up(api), "-1.00"), "reminder": {"text": "Rever"}})
    api.cookies.clear()
    sign_up(api, "outra@example.com")
    assert listed(api) == []
    path = f"/finance/reminders/{entry}"
    assert api.put(path, json={"text": "x"}, headers=WEB).status_code == 404
    assert api.delete(path, headers=WEB).status_code == 404
