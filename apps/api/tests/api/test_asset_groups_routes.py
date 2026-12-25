"""Códigos agrupados nos proventos (ADR 0029): HGLG13 conta com HGLG11 nos totais."""

from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient

from carteira.api.deps import today

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
INCOME = [
    {"pay_date": "2026-01-14", "ticker": "HGLG11", "kind": "rendimento", "amount": "30.00"},
    {"pay_date": "2026-02-13", "ticker": "HGLG13", "kind": "rendimento", "amount": "8.40"},
    {"pay_date": "2026-03-16", "ticker": "XPTO11", "kind": "rendimento", "amount": "5.00"},
    {"pay_date": "2026-03-16", "ticker": "ABCD11", "kind": "rendimento", "amount": "7.00"},
]


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Iterator[None]:
    api.app.dependency_overrides[today] = lambda: date(2026, 3, 31)  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    for item in INCOME:
        assert api.post("/income", json=item, headers=WEB).status_code == 201


def sign_up_again(api: TestClient, email: str) -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/login", json=body, headers=WEB).status_code == 200


def ranking(api: TestClient) -> dict[str, dict[str, Any]]:
    body = api.get("/income", headers=WEB).json()
    return {item["ticker"]: item for item in body["tickers"]}


def by_ticker(api: TestClient) -> dict[str, dict[str, Any]]:
    body = api.get("/income/analysis?start=2026-01&end=2026-03", headers=WEB).json()
    return {item["key"]: item for item in body["by_ticker"]}


def group(api: TestClient, ticker: str, parent: str) -> Any:
    return api.put(f"/assets/groups/{ticker}", json={"parent": parent}, headers=WEB)


def test_a_receipt_counts_with_its_fund_in_the_ranking(api: TestClient) -> None:
    sign_up(api)

    found = ranking(api)

    assert "HGLG13" not in found
    assert found["HGLG11"]["total"] == "38.40"
    assert found["HGLG11"]["parts"] == [
        {"ticker": "HGLG11", "total": "30.00"},
        {"ticker": "HGLG13", "total": "8.40"},
    ]
    assert found["ABCD11"]["parts"] == []


def test_the_statement_keeps_the_original_code(api: TestClient) -> None:
    sign_up(api)

    events = api.get("/income", headers=WEB).json()["events"]

    assert "HGLG13" in {event["ticker"] for event in events}


def test_the_analysis_groups_the_receipt_with_the_fund_and_its_class(api: TestClient) -> None:
    sign_up(api)

    found = by_ticker(api)
    body = api.get("/income/analysis?start=2026-01&end=2026-03", headers=WEB).json()

    assert found["HGLG11"]["total"] == "38.40"
    assert [part["ticker"] for part in found["HGLG11"]["parts"]] == ["HGLG11", "HGLG13"]
    assert "HGLG13" not in body["available_tickers"]
    filtered = api.get(
        "/income/analysis?start=2026-01&end=2026-03&ticker=HGLG11", headers=WEB
    ).json()
    assert filtered["totals"][0]["total"] == "38.40"


def test_the_position_income_includes_the_receipt(api: TestClient) -> None:
    sign_up(api)
    trade = {
        "trade_date": "2026-01-05",
        "ticker": "HGLG11",
        "side": "buy",
        "quantity": "10",
        "unit_price": "160.00",
        "fees": "0",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201

    positions = api.get("/portfolio", headers=WEB).json()["positions"]

    [fund] = [item for item in positions if item["ticker"] == "HGLG11"]
    assert fund["income_received"] == "38.40"


def test_the_automatic_group_is_listed_and_can_be_kept_apart(api: TestClient) -> None:
    sign_up(api)
    listed = api.get("/assets/groups", headers=WEB).json()
    assert listed == [{"ticker": "HGLG13", "parent": "HGLG11", "automatic": True}]

    response = group(api, "hglg13", "HGLG13")

    assert response.status_code == 200, response.text
    assert ranking(api)["HGLG13"]["total"] == "8.40"
    assert ranking(api)["HGLG11"]["parts"] == []
    assert api.delete("/assets/groups/HGLG13", headers=WEB).status_code == 204
    assert ranking(api)["HGLG11"]["total"] == "38.40"


def test_a_code_the_rule_misses_is_grouped_by_hand(api: TestClient) -> None:
    sign_up(api)

    response = group(api, "XPTO11", "ABCD11")

    assert response.json() == {"ticker": "XPTO11", "parent": "ABCD11", "automatic": False}
    assert ranking(api)["ABCD11"]["total"] == "12.00"
    assert "XPTO11" not in ranking(api)


def test_a_chain_made_by_hand_is_refused(api: TestClient) -> None:
    sign_up(api)
    assert group(api, "XPTO11", "ABCD11").status_code == 200

    response = group(api, "HGLG13", "XPTO11")

    assert response.status_code == 422
    assert "ABCD11" in response.json()["detail"]


def test_the_main_code_cannot_join_its_own_receipt(api: TestClient) -> None:
    sign_up(api)

    response = group(api, "HGLG11", "HGLG13")

    assert response.status_code == 422
    assert "HGLG13 já conta com HGLG11" in response.json()["detail"]


def test_an_invalid_code_is_refused(api: TestClient) -> None:
    sign_up(api)

    assert group(api, "HGLG13", "não vale").status_code == 422


def test_groups_need_the_web_header(api: TestClient) -> None:
    sign_up(api)

    response = api.put("/assets/groups/HGLG13", json={"parent": "HGLG11"})

    assert response.status_code == 403


def test_someone_else_groups_are_not_seen_nor_removed(api: TestClient) -> None:
    sign_up(api, "bia@example.com")
    assert group(api, "XPTO11", "ABCD11").status_code == 200
    sign_up(api)

    assert "XPTO11" in ranking(api)
    listed = api.get("/assets/groups", headers=WEB).json()
    assert "XPTO11" not in {item["ticker"] for item in listed}
    assert api.delete("/assets/groups/XPTO11", headers=WEB).status_code == 404
    sign_up_again(api, "bia@example.com")
    assert ranking(api)["ABCD11"]["total"] == "12.00"  # o da bia continua lá


def test_the_export_has_the_groups_made_by_hand(api: TestClient) -> None:
    sign_up(api)
    group(api, "XPTO11", "ABCD11")

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert exported["version"] == 52
    assert exported["asset_groups"] == [{"ticker": "XPTO11", "parent": "ABCD11"}]


def analysis(api: TestClient, query: str = "") -> dict[str, Any]:
    body: dict[str, Any] = api.get(
        f"/income/analysis?start=2026-01&end=2026-03{query}", headers=WEB
    ).json()
    return body


def test_the_analysis_separates_normal_and_subscription_income(api: TestClient) -> None:
    sign_up(api)

    body = analysis(api, "&ticker=HGLG11")

    origin = {item["key"]: item for item in body["by_origin"]}
    assert (origin["main"]["total"], origin["subscription"]["total"]) == ("30.00", "8.40")
    assert body["totals"][0]["total"] == "38.40"  # o total do fundo segue com a subscrição
    assert {item["key"]: item["total"] for item in body["by_code"]} == {
        "HGLG11": "30.00",
        "HGLG13": "8.40",
    }
    assert {(o["code"], o["main"]) for o in body["available_codes"]} >= {
        ("HGLG11", "HGLG11"),
        ("HGLG13", "HGLG11"),
    }


def test_the_analysis_can_show_only_one_code_of_the_fund(api: TestClient) -> None:
    sign_up(api)

    body = analysis(api, "&ticker=HGLG11&code=hglg13&split=origin")

    assert body["totals"][0]["total"] == "8.40"
    assert [(m["month"], m["key"], m["amount"]) for m in body["month_split"]] == [
        ("2026-02", "subscription", "8.40")
    ]
    # As opções não somem ao filtrar: dá para trocar de código.
    assert {o["code"] for o in body["available_codes"]} >= {"HGLG11", "HGLG13"}
    by_code = analysis(api, "&ticker=HGLG11&split=code")["month_split"]
    assert {(m["month"], m["key"]) for m in by_code} == {
        ("2026-01", "HGLG11"),
        ("2026-02", "HGLG13"),
    }


def test_kept_apart_the_receipt_is_normal_income_again(api: TestClient) -> None:
    sign_up(api)
    assert group(api, "HGLG13", "HGLG13").status_code == 200

    body = analysis(api)

    assert {item["key"] for item in body["by_origin"]} == {"main"}


def test_the_code_filter_never_reaches_someone_elses_income(api: TestClient) -> None:
    sign_up(api)
    sign_up(api, "bia@example.com")
    api.cookies.clear()
    body = {"email": "carla@example.com", "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201

    result = analysis(api, "&code=HGLG13&split=code")

    assert (result["totals"], result["by_origin"], result["month_split"]) == ([], [], [])
    assert result["available_codes"] == []
    assert api.get("/income/analysis?code=" + "x" * 40, headers=WEB).status_code == 422
