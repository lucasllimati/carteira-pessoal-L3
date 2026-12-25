"""Cenários guardados do simulador: guardar, trocar, apagar, limites, isolamento e LGPD."""

import uuid

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/simulator-scenarios"
INPUTS: dict[str, object] = {
    "goal": "amount",
    "start": "15000.10",
    "monthly": "1000.00",
    "target": "1000000.00",
    "years": 20,
    "rate_kind": "yearly",
    "low": "7.5",
    "base": "10.5",
    "high": "13.5",
    "inflation": "4.1234",
    "raise_pct": "4",
    "fee": "0",
    "tax": "regressive",
    "withdraw": "0",
    "withdraw_year": None,
    "keep_investing": False,
    "volatility": "10",
    "one_offs": [{"kind": "in", "year": 5, "amount": "20000.00"}],
}


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def save(api: TestClient, name: str = "Aposentar aos 50", **inputs: object) -> str:
    body = {"name": name, "inputs": {**INPUTS, **inputs}}
    response = api.post(URL, json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def test_a_scenario_is_saved_exactly_changed_and_deleted(api: TestClient) -> None:
    sign_up(api)
    scenario = save(api)
    assert api.get(URL, headers=WEB).json() == [
        {"id": scenario, "name": "Aposentar aos 50", "inputs": INPUTS}
    ]

    changed = {"name": "Com mais aporte", "inputs": {**INPUTS, "monthly": "2500.00"}}
    assert api.put(f"{URL}/{scenario}", json=changed, headers=WEB).status_code == 204
    assert api.get(URL, headers=WEB).json() == [{"id": scenario, **changed}]

    assert api.delete(f"{URL}/{scenario}", headers=WEB).status_code == 204
    assert api.delete(f"{URL}/{scenario}", headers=WEB).status_code == 404
    assert api.get(URL, headers=WEB).json() == []


@pytest.mark.parametrize(
    "bad",
    [
        {"start": "-1"},
        {"start": "1.234"},
        {"monthly": "NaN"},
        {"target": "10000000000001"},
        {"years": 0},
        {"years": 51},
        {"base": "1000.1"},
        {"tax": "isento"},
        {"extra": "x"},
        {"one_offs": [{"kind": "in", "year": 1, "amount": "1"}] * 11},
    ],
)
def test_impossible_premises_are_refused(api: TestClient, bad: dict[str, object]) -> None:
    sign_up(api)

    body = {"name": "x", "inputs": {**INPUTS, **bad}}

    assert api.post(URL, json=body, headers=WEB).status_code == 422


@pytest.mark.parametrize("name", ["", "   ", "cpf 123.456.789-09", "a" * 61])
def test_the_name_is_checked(api: TestClient, name: str) -> None:
    sign_up(api)

    body = {"name": name, "inputs": INPUTS}

    assert api.post(URL, json=body, headers=WEB).status_code == 422


def test_there_is_a_limit_per_person(api: TestClient) -> None:
    sign_up(api)
    for number in range(20):
        save(api, f"Cenário {number}")

    refused = api.post(URL, json={"name": "Mais um", "inputs": INPUTS}, headers=WEB)

    assert refused.status_code == 422
    assert "20 cenários" in refused.json()["detail"]


def test_someone_elses_scenario_does_not_exist(api: TestClient) -> None:
    sign_up(api)
    hers = save(api)
    sign_up(api, "bruno@example.com")

    body = {"name": "x", "inputs": INPUTS}
    assert api.get(URL, headers=WEB).json() == []
    for target in (hers, str(uuid.uuid4()), "abc"):
        assert api.put(f"{URL}/{target}", json=body, headers=WEB).status_code == 404
        assert api.delete(f"{URL}/{target}", headers=WEB).status_code == 404


def test_needs_a_session_and_the_web_header(api: TestClient) -> None:
    assert api.get(URL, headers=WEB).status_code == 401
    sign_up(api)
    assert api.post(URL, json={"name": "x", "inputs": INPUTS}).status_code == 403


def test_the_export_brings_the_scenarios(api: TestClient) -> None:
    sign_up(api)
    save(api)

    export = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert export["simulator_scenarios"] == [{"name": "Aposentar aos 50", "inputs": INPUTS}]
