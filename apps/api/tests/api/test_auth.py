"""Cadastro, login, sessão e logout com banco real."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def register(api: TestClient, email: str = "Ana@Example.com", password: str = PASSWORD) -> object:
    return api.post("/auth/register", json={"email": email, "password": password}, headers=WEB)


def test_register_creates_account_and_logs_in(api: TestClient) -> None:
    response = register(api)

    assert response.status_code == 201  # type: ignore[attr-defined]
    cookie = api.cookies.get("carteira_session")
    assert cookie
    assert api.get("/auth/me").json() == {"email": "ana@example.com"}


def test_session_cookie_is_http_only_and_same_site_lax(api: TestClient) -> None:
    header = register(api).headers["set-cookie"].lower()  # type: ignore[attr-defined]

    assert "httponly" in header
    assert "samesite=lax" in header
    assert "path=/" in header


def test_duplicate_email_is_rejected(api: TestClient) -> None:
    register(api)
    api.cookies.clear()

    response = register(api, email="ana@example.com ")

    assert response.status_code == 409  # type: ignore[attr-defined]


@pytest.mark.parametrize("password", ["curta", "senha123456789"])
def test_weak_password_is_rejected(api: TestClient, password: str) -> None:
    response = register(api, password=password)

    assert response.status_code == 422  # type: ignore[attr-defined]


def test_invalid_email_is_rejected(api: TestClient) -> None:
    assert register(api, email="sem-arroba").status_code == 422  # type: ignore[attr-defined]


def test_login_with_wrong_password_or_unknown_email_gives_the_same_answer(api: TestClient) -> None:
    register(api)
    api.cookies.clear()

    wrong = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": "x" * 20}, headers=WEB
    )
    unknown = api.post(
        "/auth/login", json={"email": "bia@example.com", "password": "x" * 20}, headers=WEB
    )

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_login_and_logout(api: TestClient) -> None:
    register(api)
    api.cookies.clear()

    login = api.post(
        "/auth/login", json={"email": "ANA@example.com", "password": PASSWORD}, headers=WEB
    )
    assert login.status_code == 200
    assert api.get("/auth/me").status_code == 200

    stolen = api.cookies.get("carteira_session")
    assert api.post("/auth/logout", headers=WEB).status_code == 204
    assert api.get("/auth/me").status_code == 401

    api.cookies.set("carteira_session", stolen or "")
    assert api.get("/auth/me").status_code == 401


def test_me_without_session_is_401(api: TestClient) -> None:
    assert api.get("/auth/me").status_code == 401
    api.cookies.set("carteira_session", "token-inventado")
    assert api.get("/auth/me").status_code == 401


def test_repeated_failed_logins_are_throttled(api: TestClient) -> None:
    register(api)
    api.cookies.clear()
    body = {"email": "ana@example.com", "password": "x" * 20}

    statuses = [api.post("/auth/login", json=body, headers=WEB).status_code for _ in range(6)]

    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429
    ok = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert ok.status_code == 429


def test_mutations_require_the_web_client_header(api: TestClient) -> None:
    response = api.post("/auth/register", json={"email": "ana@example.com", "password": PASSWORD})

    assert response.status_code == 403


def test_registration_is_closed_outside_local(session_factory: object) -> None:
    from carteira.api.deps import get_session_factory  # noqa: PLC0415
    from carteira.api.main import create_app  # noqa: PLC0415
    from carteira.core.config import AppEnv  # noqa: PLC0415
    from conftest import make_settings  # noqa: PLC0415

    app = create_app(make_settings(AppEnv.PROD))
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    client = TestClient(app)

    response = client.post(
        "/auth/register", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )

    assert response.status_code == 403


def test_logout_without_session_is_harmless(api: TestClient) -> None:
    assert api.post("/auth/logout", headers=WEB).status_code == 204


def test_malformed_email_on_login_gets_the_generic_answer(api: TestClient) -> None:
    response = api.post(
        "/auth/login", json={"email": "sem-arroba", "password": "x" * 20}, headers=WEB
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail ou senha incorretos."


def test_default_session_factory_is_built_from_settings() -> None:
    from sqlalchemy.orm import sessionmaker  # noqa: PLC0415

    from carteira.api.deps import get_session_factory  # noqa: PLC0415

    get_session_factory.cache_clear()
    try:
        assert isinstance(get_session_factory(), sessionmaker)
    finally:
        get_session_factory.cache_clear()
