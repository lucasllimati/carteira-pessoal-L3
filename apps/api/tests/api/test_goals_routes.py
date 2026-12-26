"""Metas salvas (patrimônio e renda passiva): gravar, trocar, apagar, exportar, isolamento."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def goals(api: TestClient) -> list[dict[str, object]]:
    return api.get("/goals", headers=WEB).json()  # type: ignore[no-any-return]


def put(api: TestClient, kind: str, **body: object) -> int:
    return api.put(f"/goals/{kind}", json=body, headers=WEB).status_code


def test_a_goal_is_saved_replaced_and_deleted(api: TestClient) -> None:
    sign_up(api)

    assert put(api, "net_worth", target="100000.00", target_month="2030-12") == 204
    assert put(api, "net_worth", target="200000.00") == 204

    assert goals(api) == [{"kind": "net_worth", "target": "200000.00", "target_month": None}]
    assert api.delete("/goals/net_worth", headers=WEB).status_code == 204
    assert api.delete("/goals/net_worth", headers=WEB).status_code == 404


def test_bad_goals_are_refused(api: TestClient) -> None:
    sign_up(api)

    assert put(api, "net_worth", target="0") == 422
    assert put(api, "net_worth", target="1.001") == 422
    assert put(api, "net_worth", target="10", target_month="2030-13") == 422
    assert put(api, "casa", target="10") == 422
    assert (
        put(api, "net_worth", target="10", target_month="20" + chr(0x661) + chr(0x662) + "-01")
        == 422
    )


def test_another_person_sees_and_deletes_nothing_of_mine(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    put(api, "passive_income", target="3000.00", target_month="2031-01")
    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    sign_up(api, "bia@example.com")

    assert goals(api) == []
    assert api.delete("/goals/passive_income", headers=WEB).status_code == 404
    assert export["version"] == 58
    assert export["financial_goals"] == [
        {"kind": "passive_income", "target": "3000.00", "target_month": "2031-01"}
    ]


def test_goals_need_the_web_client_header(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/goals").status_code == 403
