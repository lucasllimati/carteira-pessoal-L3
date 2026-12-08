"""Toda resposta da API sai sem cache e com nosniff, inclusive 404 e /health."""

import pytest
from fastapi.testclient import TestClient

from carteira.api.main import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


@pytest.mark.parametrize("path", ["/health", "/rota-que-nao-existe", "/portfolio"])
def test_every_response_is_private(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
