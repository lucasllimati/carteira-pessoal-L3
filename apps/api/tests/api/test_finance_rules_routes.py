"""Tela de regras (Finanças F3c): criar à mão, editar, testar antes de gravar e isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, name: str = "Conta Inter") -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-11-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def categories(api: TestClient) -> dict[str, str]:
    return {c["name"]: c["id"] for c in api.get("/finance/categories", headers=WEB).json()}


def spend(api: TestClient, account_id: str, amount: str, description: str) -> str:
    body = {
        "account_id": account_id,
        "posted_on": "2026-11-05",
        "amount": amount,
        "description": description,
    }
    response = api.post("/finance/transactions", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def by_id(api: TestClient) -> dict[str, dict[str, object]]:
    rows = api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB).json()
    return {t["id"]: t for t in rows}


def create(api: TestClient, **body: object) -> dict[str, object]:
    response = api.post("/finance/rules/manual", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_rule_made_by_hand_categorizes_what_it_matches(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    transport = categories(api)["Transporte"]
    uber = spend(api, bank, "-25.00", "UBER TRIP 1234")
    other = spend(api, bank, "-40.00", "Padaria")

    result = create(api, pattern="uber trip", category_id=transport)

    assert result["recategorized"] == 1
    rows = by_id(api)
    assert (rows[uber]["category_id"], rows[uber]["category_source"]) == (transport, "rule")
    assert rows[other]["category_id"] is None
    [rule] = api.get("/finance/rules", headers=WEB).json()
    assert rule["pattern"] == "UBER TRIP"


def test_account_and_value_range_limit_the_rule(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    card = account(api, "Outra conta")
    fuel = categories(api)["Transporte"]
    small = spend(api, bank, "-30.00", "POSTO SHELL")
    big = spend(api, bank, "-250.00", "POSTO SHELL")
    elsewhere = spend(api, card, "-250.00", "POSTO SHELL")

    create(
        api,
        pattern="posto shell",
        category_id=fuel,
        account_id=bank,
        min_amount="100.00",
        max_amount="500.00",
    )

    rows = by_id(api)
    assert [rows[i]["category_id"] for i in (small, big, elsewhere)] == [None, fuel, None]


def test_editing_a_rule_moves_what_it_categorized(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    tx = spend(api, bank, "-60.00", "IFOOD PEDIDO")
    rule_id = create(api, pattern="ifood", category_id=names["Alimentação"])["rule_id"]
    body = {"pattern": "ifood", "category_id": names["Lazer"]}

    response = api.put(f"/finance/rules/{rule_id}", json=body, headers=WEB)

    assert (response.status_code, response.json()["recategorized"]) == (200, 1)
    assert by_id(api)[tx]["category_id"] == names["Lazer"]


def test_narrowing_a_rule_releases_what_it_no_longer_matches(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    market = categories(api)["Mercado"]
    tx = spend(api, bank, "-20.00", "MERCADO BOM PRECO")
    rule_id = create(api, pattern="mercado", category_id=market)["rule_id"]
    body = {"pattern": "mercado", "category_id": market, "min_amount": "50.00"}

    assert api.put(f"/finance/rules/{rule_id}", json=body, headers=WEB).json() == {
        "recategorized": 1
    }
    assert by_id(api)[tx]["category_id"] is None


def test_the_preview_counts_without_writing(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    names = categories(api)
    spend(api, bank, "-25.00", "UBER TRIP A")
    spend(api, bank, "-30.00", "UBER TRIP B")
    chosen = spend(api, bank, "-15.00", "UBER EATS")
    api.patch(
        f"/finance/transactions/{chosen}", json={"category_id": names["Alimentação"]}, headers=WEB
    )
    query = {"pattern": "uber", "category_id": names["Transporte"]}

    preview = api.post("/finance/rules/preview", json=query, headers=WEB)

    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert (body["matched"], body["changed"], body["kept_manual"]) == (3, 2, 1)
    assert {e["description"] for e in body["examples"]} == {
        "UBER TRIP A",
        "UBER TRIP B",
        "UBER EATS",
    }
    assert api.get("/finance/rules", headers=WEB).json() == []


def test_bad_rules_are_refused(api: TestClient) -> None:
    sign_up(api)
    account(api)
    food = categories(api)["Alimentação"]

    def status(**body: object) -> int:
        payload = {"pattern": "padaria", "category_id": food, **body}
        return api.post("/finance/rules/manual", json=payload, headers=WEB).status_code

    assert status(pattern="ab") == 422
    assert status(min_amount="-1.00") == 422
    assert status(min_amount="10.001") == 422
    assert status(min_amount="100.00", max_amount="10.00") == 422


def test_another_person_cannot_use_or_touch_my_rules(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = account(api)
    ana_food = categories(api)["Alimentação"]
    rule_id = create(api, pattern="padaria", category_id=ana_food)["rule_id"]
    sign_up(api, "bia@example.com")
    bia_bank = account(api)
    bia_food = categories(api)["Alimentação"]
    mine = {"pattern": "padaria", "category_id": bia_food}

    assert api.put(f"/finance/rules/{rule_id}", json=mine, headers=WEB).status_code == 404
    assert (
        api.post(
            "/finance/rules/manual", json={**mine, "category_id": ana_food}, headers=WEB
        ).status_code
        == 404
    )
    assert (
        api.post(
            "/finance/rules/manual", json={**mine, "account_id": ana_bank}, headers=WEB
        ).status_code
        == 404
    )
    bia_rule = create(api, pattern="mercado", category_id=bia_food)["rule_id"]

    def preview(**change: object) -> int:
        body = {**mine, **change}
        return api.post("/finance/rules/preview", json=body, headers=WEB).status_code

    assert preview(rule_id=rule_id) == 404
    assert preview(category_id=ana_food) == 404
    assert preview(account_id=ana_bank) == 404
    bia_url = f"/finance/rules/{bia_rule}"
    assert api.put(bia_url, json={**mine, "category_id": ana_food}, headers=WEB).status_code == 404
    assert api.put(bia_url, json={**mine, "account_id": ana_bank}, headers=WEB).status_code == 404
    assert [r["id"] for r in api.get("/finance/rules", headers=WEB).json()] == [bia_rule]
    assert bia_bank


def test_one_preview_per_person_at_a_time(api: TestClient) -> None:
    from carteira.api.report_gate import ReportBusyError, get_finance_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    account(api)
    query = {"pattern": "uber", "category_id": categories(api)["Transporte"]}
    api.app.dependency_overrides[get_finance_gate] = Busy  # type: ignore[attr-defined]
    try:
        response = api.post("/finance/rules/preview", json=query, headers=WEB)
    finally:
        api.app.dependency_overrides.pop(get_finance_gate, None)  # type: ignore[attr-defined]

    assert response.status_code == 429
