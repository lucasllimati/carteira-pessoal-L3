"""Objetivos com nome e prazo: criar, editar, ligar a uma conta, apagar, isolamento."""

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TRIP = {"name": "Viagem", "target": "8000.00", "saved": "1500.00", "target_month": "2027-07"}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def listed(api: TestClient) -> list[dict[str, object]]:
    return api.get("/objectives", headers=WEB).json()  # type: ignore[no-any-return]


def create(api: TestClient, **body: object) -> str:
    response = api.post("/objectives", json={**TRIP, **body}, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def account(api: TestClient) -> str:
    body = {"name": "Caixinha", "institution": "inter", "opening_date": "2026-11-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_an_objective_is_created_edited_and_deleted(api: TestClient) -> None:
    sign_up(api)
    objective = create(api)
    linked = account(api)

    edit = {
        **TRIP,
        "target": "9000.00",
        "target_month": None,
        "account_id": linked,
        "holding_id": None,
    }
    assert api.put(f"/objectives/{objective}", json=edit, headers=WEB).status_code == 204

    nothing = {"box": None, "follows": None, "ticker": None, "category_id": None}
    assert listed(api) == [{"id": objective, **edit, "saved": "1500.00", **nothing}]
    assert api.delete(f"/objectives/{objective}", headers=WEB).status_code == 204
    assert api.delete(f"/objectives/{objective}", headers=WEB).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"name": "   "},
        {"name": "x" * 61},
        {"name": "Conta 12345-6"},
        {"target": "0"},
        {"saved": "-1"},
        {"target_month": "2027-13"},
        {"account_id": str(uuid.uuid4())},
        {"follows": "asset"},
        {"follows": "asset", "ticker": "^BVSP"},
        {"ticker": "ITSA4"},
        {"follows": "spending"},
        {"follows": "spending", "category_id": str(uuid.uuid4())},
        {"follows": "fixed_income", "ticker": "ITSA4"},
        {"follows": "lua"},
    ],
)
def test_bad_objectives_are_refused(api: TestClient, body: dict[str, object]) -> None:
    sign_up(api)

    assert api.post("/objectives", json={**TRIP, **body}, headers=WEB).status_code in {404, 422}
    assert listed(api) == []


def test_there_is_a_limit_per_person(api: TestClient) -> None:
    sign_up(api)
    for number in range(30):
        create(api, name=f"Objetivo {number}")

    assert api.post("/objectives", json=TRIP, headers=WEB).status_code == 422


def test_another_person_cannot_see_edit_delete_or_link_mine(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    objective = create(api, account_id=account(api))
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    mine = str(export["objectives"][0]["account_id"])
    sign_up(api, "bia@example.com")

    assert listed(api) == []
    assert api.put(f"/objectives/{objective}", json=TRIP, headers=WEB).status_code == 404
    assert api.delete(f"/objectives/{objective}", headers=WEB).status_code == 404
    assert (
        api.post("/objectives", json={**TRIP, "account_id": mine}, headers=WEB).status_code == 404
    )
    assert api.put("/objectives/nao-e-uuid", json=TRIP, headers=WEB).status_code == 404
    assert export["objectives"][0]["name"] == "Viagem"


def test_objectives_need_session_and_web_header(api: TestClient) -> None:
    assert api.get("/objectives", headers=WEB).status_code == 401
    sign_up(api)

    assert api.get("/objectives").status_code == 403


@pytest.mark.parametrize(
    "extra",
    [{"kind": "credit_card", "closing_day": 1, "due_day": 10}, {"currency": "USD"}],
)
def test_only_a_non_card_account_in_reais_can_be_followed(
    api: TestClient, extra: dict[str, object]
) -> None:
    sign_up(api)
    body = {"name": "Outra", "institution": "inter", "opening_date": "2026-11-01", **extra}
    created = api.post("/finance/accounts", json=body, headers=WEB)
    assert created.status_code == 201, created.text

    linked = {**TRIP, "account_id": created.json()["id"]}

    assert api.post("/objectives", json=linked, headers=WEB).status_code == 422


def test_objectives_do_not_depend_on_the_portfolio_header(api: TestClient) -> None:
    sign_up(api)
    stale = {**WEB, "X-Carteira-Portfolio": str(uuid.uuid4())}

    assert api.post("/objectives", json=TRIP, headers=stale).status_code == 201


def test_deleting_the_linked_account_keeps_the_objective_unlinked(api: TestClient) -> None:
    sign_up(api)
    acct = account(api)
    objective = create(api, account_id=acct)

    assert api.delete(f"/finance/accounts/{acct}", headers=WEB).status_code == 204

    [found] = listed(api)
    assert found["id"] == objective
    assert (found["account_id"], found["saved"]) == (None, "1500.00")


def expense_category(api: TestClient) -> str:
    items = api.get("/finance/categories", headers=WEB).json()
    return str(next(c["id"] for c in items if c["kind"] == "expense"))


def test_an_objective_follows_an_asset_the_fixed_income_or_a_category(api: TestClient) -> None:
    sign_up(api)
    create(api, follows="asset", ticker="itsa4")
    create(api, follows="fixed_income")
    category = expense_category(api)
    create(api, follows="spending", category_id=category)

    found = [(o["follows"], o["ticker"], o["category_id"]) for o in listed(api)]

    assert found == [
        ("asset", "ITSA4", None),
        ("fixed_income", None, None),
        ("spending", None, category),
    ]


def test_it_follows_one_thing_only(api: TestClient) -> None:
    sign_up(api)
    body = {**TRIP, "follows": "fixed_income", "account_id": account(api)}

    assert api.post("/objectives", json=body, headers=WEB).status_code == 422


def test_the_category_of_another_person_or_of_income_is_not_found(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    mine = expense_category(api)
    items = api.get("/finance/categories", headers=WEB).json()
    income = next(c["id"] for c in items if c["kind"] == "income")
    refused = {**TRIP, "follows": "spending", "category_id": income}
    assert api.post("/objectives", json=refused, headers=WEB).status_code == 404

    sign_up(api, "bia@example.com")
    stolen = {**TRIP, "follows": "spending", "category_id": mine}
    assert api.post("/objectives", json=stolen, headers=WEB).status_code == 404


def test_deleting_the_category_keeps_the_objective_without_it(api: TestClient) -> None:
    sign_up(api)
    created = api.post(
        "/finance/categories", json={"kind": "expense", "name": "Assinaturas novas"}, headers=WEB
    )
    category = created.json()["id"]
    create(api, follows="spending", category_id=category)

    assert api.delete(f"/finance/categories/{category}", headers=WEB).status_code == 204

    [found] = listed(api)
    assert (found["follows"], found["category_id"]) == ("spending", None)
