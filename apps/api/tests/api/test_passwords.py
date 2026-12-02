"""Troca de senha (logado) e redefinição por link de uso único gerado pelo administrador."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from carteira.admin import issue_reset_link
from carteira.api.deps import SESSION_COOKIE
from carteira.application.passwords import UnknownAccountError
from carteira.core.totp import TIME_STEP_SECONDS, secret_bytes
from conftest import freeze_route_clock

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
EMAIL = "ana@example.com"
PASSWORD = "cavalo bateria grampo correto"
NEW = "girassol telhado caneca azul"
BASE = "http://localhost:3000"


_CLOCK: list[datetime] = [datetime.now(UTC)]


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """O código do TOTP e o servidor no mesmo instante, longe da virada do passo."""
    _CLOCK[0] = freeze_route_clock(monkeypatch)


def code(secret: str, offset_steps: int = 0) -> str:
    totp = TOTP(secret_bytes(secret), 6, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - RFC 6238
    return totp.generate(int(_CLOCK[0].timestamp()) + offset_steps * TIME_STEP_SECONDS).decode()


def sign_up(api: TestClient, email: str = EMAIL) -> str:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    return api.cookies[SESSION_COOKIE]


def log_in(api: TestClient, password: str = PASSWORD) -> int:
    api.cookies.clear()
    return api.post(
        "/auth/login", json={"email": EMAIL, "password": password}, headers=WEB
    ).status_code


def me_with(api: TestClient, cookie: str) -> int:
    api.cookies.clear()
    api.cookies.set(SESSION_COOKIE, cookie)
    return api.get("/auth/me", headers=WEB).status_code


def change(api: TestClient, **body: str) -> int:
    payload = {"current_password": PASSWORD, "new_password": NEW} | body
    return api.post("/account/password", json=payload, headers=WEB).status_code


def token_of(link: str) -> str:
    assert link.startswith(f"{BASE}/redefinir-senha#")
    return link.split("#", 1)[1]


def reset(api: TestClient, token: str, password: str = NEW) -> int:
    api.cookies.clear()
    return api.post(
        "/auth/password/reset", json={"token": token, "new_password": password}, headers=WEB
    ).status_code


# --- troca (logado) ---------------------------------------------------------------------


def test_change_password_rotates_the_session_and_ends_the_others(api: TestClient) -> None:
    other_device = sign_up(api)
    assert log_in(api) == 200
    old_cookie = api.cookies[SESSION_COOKIE]

    assert change(api) == 204

    new_cookie = api.cookies[SESSION_COOKIE]
    assert new_cookie != old_cookie
    assert me_with(api, new_cookie) == 200
    assert me_with(api, old_cookie) == 401
    assert me_with(api, other_device) == 401
    assert log_in(api, PASSWORD) == 401
    assert log_in(api, NEW) == 200
    actions = [row["action"] for row in api.get("/account/activity", headers=WEB).json()]
    assert "password.changed" in actions


def test_change_password_needs_the_current_password(api: TestClient) -> None:
    sign_up(api)

    assert change(api, current_password="senha errada de verdade") == 403
    assert log_in(api, PASSWORD) == 200


@pytest.mark.parametrize("new_password", ["curta", PASSWORD, "1234567890123"])
def test_change_password_refuses_weak_or_same(api: TestClient, new_password: str) -> None:
    sign_up(api)

    assert change(api, new_password=new_password) == 422
    assert log_in(api, PASSWORD) == 200


def test_change_password_asks_the_code_when_two_factor_is_on(api: TestClient) -> None:
    sign_up(api)
    secret = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB).json()[
        "secret"
    ]
    assert (
        api.post("/account/2fa/enable", json={"code": code(secret, -1)}, headers=WEB).status_code
        == 200
    )

    assert change(api) == 422
    assert change(api, code=code(secret)) == 204


def test_change_password_needs_login(api: TestClient) -> None:
    api.cookies.clear()

    assert change(api) == 401


# --- redefinição por link ---------------------------------------------------------------


def test_reset_link_sets_a_new_password_once_and_ends_every_session(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    session = sign_up(api)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(link)) == 204

    assert me_with(api, session) == 401
    assert log_in(api, PASSWORD) == 401
    assert log_in(api, NEW) == 200
    assert reset(api, token_of(link), "outra frase longa de senha") == 400
    assert log_in(api, NEW) == 200
    actions = [row["action"] for row in api.get("/account/activity", headers=WEB).json()]
    assert "password.reset" in actions


def test_a_new_link_cancels_the_previous_one(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    first = issue_reset_link(session_factory, EMAIL, base_url=BASE)
    second = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(first)) == 400
    assert reset(api, token_of(second)) == 204


def test_an_expired_or_unknown_link_is_refused(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    old = issue_reset_link(
        session_factory, EMAIL, base_url=BASE, now=datetime.now(UTC) - timedelta(hours=1)
    )

    assert reset(api, token_of(old)) == 400
    assert reset(api, "x" * 43) == 400
    assert log_in(api, PASSWORD) == 200


def test_a_weak_password_does_not_spend_the_link(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(link), "curta") == 422
    assert reset(api, token_of(link)) == 204


def test_reset_keeps_two_factor_on(api: TestClient, session_factory: sessionmaker[Session]) -> None:
    sign_up(api)
    secret = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB).json()[
        "secret"
    ]
    api.post("/account/2fa/enable", json={"code": code(secret, -1)}, headers=WEB)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(link)) == 204

    api.cookies.clear()
    body = api.post("/auth/login", json={"email": EMAIL, "password": NEW}, headers=WEB).json()
    assert body["two_factor_required"] is True


def test_reset_needs_the_web_client(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)
    api.cookies.clear()

    response = api.post("/auth/password/reset", json={"token": token_of(link), "new_password": NEW})

    assert response.status_code == 403


def test_the_link_is_only_for_existing_accounts(session_factory: sessionmaker[Session]) -> None:
    with pytest.raises(UnknownAccountError):
        issue_reset_link(session_factory, "ninguem@example.com", base_url=BASE)


def test_one_persons_link_does_not_touch_another(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api, "bia@example.com")
    sign_up(api, EMAIL)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(link)) == 204

    api.cookies.clear()
    bia = api.post(
        "/auth/login", json={"email": "bia@example.com", "password": PASSWORD}, headers=WEB
    )
    assert bia.status_code == 200


@pytest.mark.parametrize("base_url", ["javascript:alert(1)", "localhost:3000", "ftp://host"])
def test_the_link_needs_an_http_base(session_factory: sessionmaker[Session], base_url: str) -> None:
    with pytest.raises(ValueError, match="base-url"):
        issue_reset_link(session_factory, EMAIL, base_url=base_url)


def turn_on_two_factor(api: TestClient) -> str:
    secret = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB).json()[
        "secret"
    ]
    enabled = api.post("/account/2fa/enable", json={"code": code(secret, -1)}, headers=WEB)
    assert enabled.status_code == 200
    return secret


def open_challenge(api: TestClient) -> str:
    """Login com a senha antiga até o pedido do código; devolve o cookie do desafio."""
    api.cookies.clear()
    body = api.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}, headers=WEB).json()
    assert body["two_factor_required"] is True
    return api.cookies["carteira_2fa"]


def finish_with(api: TestClient, challenge: str, secret: str) -> dict[str, object]:
    api.cookies.clear()
    api.cookies.set("carteira_2fa", challenge)
    response = api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB)
    return {"status": response.status_code, **response.json()}


def test_reset_ends_the_pending_two_factor_challenges(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    secret = turn_on_two_factor(api)
    challenge = open_challenge(api)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(link)) == 204

    result = finish_with(api, challenge, secret)
    assert (result["status"], result.get("code")) == (401, "challenge_expired")


def test_change_ends_the_pending_two_factor_challenges(api: TestClient) -> None:
    sign_up(api)
    secret = turn_on_two_factor(api)
    challenge = open_challenge(api)
    api.cookies.clear()
    api.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}, headers=WEB)
    assert api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB).status_code == 200

    assert change(api, code=code(secret, 1)) == 204

    result = finish_with(api, challenge, secret)
    assert (result["status"], result.get("code")) == (401, "challenge_expired")


def test_change_cancels_a_pending_reset_link(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert change(api) == 204

    assert reset(api, token_of(link), "outra frase longa de senha") == 400
    assert log_in(api, NEW) == 200


def test_another_persons_session_survives_reset_and_change(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    bia = sign_up(api, "bia@example.com")
    sign_up(api, EMAIL)
    assert change(api) == 204
    link = issue_reset_link(session_factory, EMAIL, base_url=BASE)

    assert reset(api, token_of(link), "outra frase longa de senha") == 204

    assert me_with(api, bia) == 200


def test_weak_new_passwords_do_not_spend_the_reauth_limit(api: TestClient) -> None:
    """Senha nova fraca é recusada antes de conferir a atual: não leva a 429."""
    sign_up(api)

    for _ in range(6):
        assert change(api, new_password="curta") == 422

    assert change(api) == 204


def test_reset_attempts_are_limited_per_ip(api: TestClient) -> None:
    statuses = [reset(api, f"{n:043d}") for n in range(21)]

    assert statuses[:20] == [400] * 20
    assert statuses[20] == 429


def test_the_link_keeps_the_base_path(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        from carteira.adapters.persistence.repositories import UserRepository  # noqa: PLC0415

        UserRepository(session).add(EMAIL, "hash-qualquer")

    link = issue_reset_link(session_factory, EMAIL, base_url="https://casa.exemplo/carteira/")

    assert link.startswith("https://casa.exemplo/carteira/redefinir-senha#")
