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


def test_hash_key_defaults_to_the_master_key_and_must_be_valid() -> None:
    other = base64.b64encode(b"h" * 32).decode()

    assert make_settings().hash_key == VALID_MASTER_KEY
    assert make_settings(app_hash_key=other).hash_key == other
    assert make_settings(app_hash_key=other).keys.master == VALID_MASTER_KEY
    with pytest.raises(ValidationError, match="APP_HASH_KEY"):
        make_settings(app_hash_key="curta")


def test_validation_errors_never_echo_the_secrets() -> None:
    with pytest.raises(ValidationError) as error:
        make_settings(app_hash_key="curta-mas-secreta")

    assert VALID_MASTER_KEY not in str(error.value)
    assert "curta-mas-secreta" not in str(error.value)
    assert "db-password" not in str(error.value)


def test_webauthn_defaults_to_localhost() -> None:
    settings = make_settings()

    assert settings.webauthn_rp_id == "localhost"
    assert settings.webauthn_origin_list == ["http://localhost:3000"]


def test_webauthn_accepts_https_origins_of_the_rp_domain() -> None:
    settings = make_settings(
        webauthn_rp_id="carteira.example.com",
        webauthn_origins="https://carteira.example.com, https://app.carteira.example.com/",
    )

    assert settings.webauthn_origin_list == [
        "https://carteira.example.com",
        "https://app.carteira.example.com",
    ]


@pytest.mark.parametrize(
    ("rp_id", "origins"),
    [
        ("carteira.example.com", "https://outro.example.com"),  # fora do domínio
        ("carteira.example.com", "http://carteira.example.com"),  # sem https
        ("carteira.example.com", "https://carteira.example.com/login"),  # não é origem
        ("https://carteira.example.com", "https://carteira.example.com"),  # RP ID com esquema
        ("carteira.example.com", ""),  # sem origem
        ("com", "https://com"),  # sufixo público, não um domínio
    ],
)
def test_webauthn_rejects_inconsistent_configuration(rp_id: str, origins: str) -> None:
    with pytest.raises(ValidationError):
        make_settings(webauthn_rp_id=rp_id, webauthn_origins=origins)


def test_second_step_is_required_outside_local_and_can_be_forced() -> None:
    assert make_settings().two_factor_required is True
    assert make_settings(app_env=AppEnv.LOCAL).two_factor_required is False
    forced = make_settings(app_env=AppEnv.LOCAL).model_copy(update={"require_two_factor": True})
    assert forced.two_factor_required is True


@pytest.mark.parametrize("extra", [{"postgres_app_user": "app"}, {"postgres_app_password": "x"}])
def test_the_app_role_needs_user_and_password(extra: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="go together"):
        Settings(_env_file=None, **extra)  # type: ignore[arg-type]


def test_only_one_tunnel_can_name_the_visitor() -> None:
    """Com os dois ligados, um header que o outro túnel não limpa seria forjável."""
    with pytest.raises(ValueError, match="only one"):
        Settings(_env_file=None, trust_cloudflare_ip=True, trust_tailscale_ip=True)
