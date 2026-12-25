"""Cashback, pontos e milhas: cadastro, ordem, limites, exportação e isolamento."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from carteira.application.finance.rewards import MAX_REWARDS

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
URL = "/finance/rewards"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def program(**changes: object) -> dict[str, object]:
    return {"name": "Programa Teste", "kind": "points", "balance": "12000", **changes}


def create(api: TestClient, **changes: object) -> dict[str, object]:
    response = api.post(URL, json=program(**changes), headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_a_program_keeps_the_balance_the_expiry_and_the_year(
    api: TestClient, engine: Engine
) -> None:
    sign_up(api)

    item = create(
        api,
        expiring="3000",
        expires_on="2027-02-10",
        result_year=2026,
        returned="300.00",
        fee="480.00",
    )

    assert (item["balance"], item["expiring"], item["expires_on"]) == (
        "12000.00",
        "3000.00",
        "2027-02-10",
    )
    assert (item["result_year"], item["returned"], item["fee"]) == (2026, "300.00", "480.00")
    assert api.get(URL, headers=WEB).json() == [item]
    with engine.connect() as connection:
        raw = connection.scalar(text("SELECT name FROM finance_rewards"))
    assert b"Teste" not in bytes(raw)


def test_what_expires_first_comes_first(api: TestClient) -> None:
    sign_up(api)
    create(api, name="Beta")
    create(api, name="alfa")
    create(api, name="Depois", expiring="1", expires_on="2027-05-01")
    create(api, name="Antes", expiring="1", expires_on="2027-01-01")

    names = [item["name"] for item in api.get(URL, headers=WEB).json()]

    assert names == ["Antes", "Depois", "alfa", "Beta"]


def test_editing_deleting_and_the_export(api: TestClient) -> None:
    sign_up(api)
    url = f"{URL}/{create(api)['id']}"

    edited = api.put(url, json=program(kind="cashback", balance="10.55"), headers=WEB).json()
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert (edited["kind"], edited["balance"]) == ("cashback", "10.55")
    [row] = exported["finance"]["rewards"]
    assert (row["name"], row["kind"], row["balance"]) == ("Programa Teste", "cashback", "10.55")
    assert api.delete(url, headers=WEB).status_code == 204
    assert api.get(URL, headers=WEB).json() == []


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "   "},
        {"kind": "outro"},
        {"balance": "-1"},
        {"balance": "10.5"},  # ponto quebrado
        {"expiring": "10"},  # sem a data
        {"expiring": "12001", "expires_on": "2027-01-01"},  # mais que o saldo
        {"result_year": 2026, "returned": "10.00"},  # sem a anuidade
    ],
)
def test_an_invalid_program_is_refused(api: TestClient, changes: dict[str, object]) -> None:
    sign_up(api)

    assert api.post(URL, json=program(**changes), headers=WEB).status_code == 422


def test_the_program_of_someone_else_does_not_exist(api: TestClient) -> None:
    sign_up(api)
    url = f"{URL}/{create(api)['id']}"
    sign_up(api, "bia@example.com")

    assert api.get(URL, headers=WEB).json() == []
    assert api.put(url, json=program(), headers=WEB).status_code == 404
    assert api.delete(url, headers=WEB).status_code == 404


def test_the_programs_need_the_web_header(api: TestClient) -> None:
    sign_up(api)

    assert api.get(URL).status_code == 403


def test_there_is_a_limit_per_person(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert MAX_REWARDS == 50
    monkeypatch.setattr("carteira.application.finance.rewards.MAX_REWARDS", 1)
    sign_up(api)
    create(api)

    assert api.post(URL, json=program(), headers=WEB).status_code == 422
