import base64

import pytest
from fastapi.testclient import TestClient

from carteira.api.main import create_app
from carteira.core.config import AppEnv, Settings


def make_settings(env: AppEnv) -> Settings:
    return Settings(
        _env_file=None,
        app_env=env,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="db-password",
    )


def test_health_returns_ok() -> None:
    client = TestClient(create_app(make_settings(AppEnv.LOCAL)))

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.parametrize(
    ("env", "expected_status"),
    [(AppEnv.LOCAL, 200), (AppEnv.STAGING, 404), (AppEnv.PROD, 404)],
)
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_disabled_outside_local(env: AppEnv, expected_status: int, path: str) -> None:
    client = TestClient(create_app(make_settings(env)))

    response = client.get(path)

    assert response.status_code == expected_status
