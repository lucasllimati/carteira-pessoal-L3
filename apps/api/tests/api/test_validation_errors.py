"""Corpo recusado = 422 com o campo e o motivo, sem devolver o que foi digitado (sem banco)."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from carteira.api.main import create_app


class Probe(BaseModel):
    value: Decimal
    targets: dict[str, Decimal] = {}


@pytest.fixture
def client() -> TestClient:
    app = create_app()

    @app.post("/probe")
    def probe(body: Probe) -> str:
        return str(body.value)

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_a_number_json_cannot_write_back_is_422_not_500(client: TestClient, literal: str) -> None:
    # O leitor de JSON do Python aceita estes literais; a resposta com eles não serializa.
    response = client.post(
        "/probe",
        content=f'{{"value": {literal}}}',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "value"]


def test_the_answer_never_repeats_the_value_typed(client: TestClient) -> None:
    response = client.post("/probe", json={"value": "segredo digitado"})

    assert response.status_code == 422
    assert "segredo" not in response.text
    assert set(response.json()["detail"][0]) == {"type", "loc", "msg"}
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("key", ["AAAA3", "\\ud800"])
def test_only_the_name_of_the_key_may_come_back(client: TestClient, key: str) -> None:
    # A chave diz qual item recusar; com um caractere inválido também é 422, não 500.
    response = client.post(
        "/probe",
        content=f'{{"value": 1, "targets": {{"{key}": "segredo"}}}}',
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 422
    assert "segredo" not in response.text
