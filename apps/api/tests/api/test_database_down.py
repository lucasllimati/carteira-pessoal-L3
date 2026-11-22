"""API com o banco fora do ar: responde rápido e com mensagem clara, nunca trava."""

import time

import pytest
from fastapi.testclient import TestClient
from psycopg.errors import QueryCanceled
from sqlalchemy.exc import OperationalError

from carteira.adapters.persistence.db import make_engine, make_session_factory
from carteira.api.deps import get_session_factory
from carteira.api.main import create_app
from carteira.core.config import AppEnv, Settings

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


@pytest.fixture
def client_without_database() -> TestClient:
    settings = Settings(_env_file=None, app_env=AppEnv.LOCAL, allow_registration=True)
    # Porta 1 recusa conexão: simula PostgreSQL parado.
    factory = make_session_factory(make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db"))
    app = create_app(settings)
    app.dependency_overrides[get_session_factory] = lambda: factory
    return TestClient(app, raise_server_exceptions=False)


def test_database_down_returns_503_with_a_clear_message(
    client_without_database: TestClient,
) -> None:
    started = time.monotonic()

    response = client_without_database.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )

    assert response.status_code == 503
    assert "banco de dados" in response.json()["detail"].lower()
    assert time.monotonic() - started < 10


@pytest.mark.parametrize(
    "body",
    [{"email": "teste", "password": PASSWORD}, {"email": "ana@example.com", "password": "12345"}],
)
def test_invalid_registration_is_rejected_before_touching_the_database(
    client_without_database: TestClient, body: dict[str, str]
) -> None:
    response = client_without_database.post("/auth/register", json=body, headers=WEB)

    assert response.status_code == 422


def test_default_database_host_is_ipv4_loopback() -> None:
    # "localhost" pode tentar IPv6 primeiro e travar com o Docker publicado só em 127.0.0.1.
    assert Settings(_env_file=None).postgres_host == "127.0.0.1"


def test_a_query_over_the_time_limit_says_so() -> None:
    settings = Settings(_env_file=None, app_env=AppEnv.LOCAL)
    app = create_app(settings)

    @app.get("/slow-for-test")
    def slow() -> None:
        raise OperationalError("SELECT 1", {}, QueryCanceled("canceling statement"))

    response = TestClient(app, raise_server_exceptions=False).get("/slow-for-test")

    assert response.status_code == 503
    assert "demorou demais" in response.json()["detail"]
