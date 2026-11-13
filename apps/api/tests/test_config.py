import base64

import pytest
from pydantic import ValidationError

from carteira.core.config import AppEnv, Settings

VALID_MASTER_KEY = base64.b64encode(b"k" * 32).decode()
VALID_SESSION_SECRET = "s" * 32


def make_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "app_env": AppEnv.PROD,
        "app_master_key": VALID_MASTER_KEY,
        "app_session_secret": VALID_SESSION_SECRET,
        "postgres_password": "db-password",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def test_local_env_accepts_empty_secrets() -> None:
    settings = Settings(_env_file=None, app_env=AppEnv.LOCAL)

    assert settings.app_master_key.get_secret_value() == ""


@pytest.mark.parametrize("env", [AppEnv.STAGING, AppEnv.PROD])
def test_protected_env_accepts_valid_secrets(env: AppEnv) -> None:
    settings = make_settings(app_env=env)

    assert settings.is_protected_env


@pytest.mark.parametrize("env", [AppEnv.STAGING, AppEnv.PROD])
@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("app_master_key", "", "APP_MASTER_KEY"),
        ("app_master_key", base64.b64encode(b"short").decode(), "APP_MASTER_KEY"),
        ("app_master_key", "not base64!!", "APP_MASTER_KEY"),
        ("app_session_secret", "short", "APP_SESSION_SECRET"),
        ("postgres_password", "", "POSTGRES_PASSWORD"),
    ],
)
def test_protected_env_rejects_weak_or_missing_secret(
    env: AppEnv, field: str, value: str, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        make_settings(app_env=env, **{field: value})
