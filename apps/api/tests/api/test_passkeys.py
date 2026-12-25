"""Passkeys (WebAuthn): cadastro com reautenticação, lista, nome, remoção, login sem senha,
desafio de uso único, contador de assinaturas, credencial alheia e isolamento.

Um autenticador de mentira (`SoftKey`, chave P-256 gerada no teste) monta as respostas
como o navegador faria; nenhum dado real.
"""

from datetime import UTC, datetime
from typing import Any

import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from carteira.api.cookies import PASSKEY_COOKIE
from carteira.core.totp import TIME_STEP_SECONDS, secret_bytes
from soft_passkey import RP_ID, SoftKey, unb64

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
ANA = "ana@example.com"
BIA = "bia@example.com"


def sign_up(api: TestClient, email: str = ANA) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def sign_in(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/login", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 200


def register_options(api: TestClient, **extra: str) -> dict[str, Any]:
    response = api.post(
        "/account/passkeys/options", json={"password": PASSWORD, **extra}, headers=WEB
    )
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()  # type: ignore[no-any-return]


def add_passkey(api: TestClient, key: SoftKey, name: str = "Celular") -> dict[str, Any]:
    options = register_options(api)
    created = api.post(
        "/account/passkeys", json={"name": name, "credential": key.create(options)}, headers=WEB
    )
    assert created.status_code == 201, created.text
    return created.json()  # type: ignore[no-any-return]


def login_options(api: TestClient) -> tuple[dict[str, Any], str]:
    response = api.post("/auth/passkey/options", headers=WEB)
    assert response.status_code == 200
    return response.json(), response.cookies[PASSKEY_COOKIE]


def actions(api: TestClient) -> list[str]:
    return [a["action"] for a in api.get("/account/activity", headers=WEB).json()]


def test_register_list_and_log_in_without_the_password(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()

    options = register_options(api)
    added = add_passkey_with(api, key, options)
    listed = api.get("/account/passkeys", headers=WEB).json()
    api.cookies.clear()
    login, _ = login_options(api)
    entered = api.post("/auth/passkey", json={"credential": key.get(login)}, headers=WEB)

    public = options["publicKey"]
    assert public["rp"]["id"] == RP_ID
    assert public["authenticatorSelection"]["userVerification"] == "required"
    assert public["authenticatorSelection"]["residentKey"] == "required"
    assert ANA.encode() not in unb64(public["user"]["id"])  # handle sem e-mail
    assert login["publicKey"]["userVerification"] == "required"
    assert [p["name"] for p in listed] == ["Celular"]
    assert "public_key" not in listed[0]
    assert added["last_used_at"] is None
    assert entered.status_code == 200, entered.text
    assert entered.json() == {"email": ANA}
    assert api.get("/auth/me").json() == {"email": ANA, "two_factor": False}
    assert {"passkey.added", "passkey.login"} <= set(actions(api))
    assert api.get("/account/passkeys", headers=WEB).json()[0]["last_used_at"] is not None


def add_passkey_with(api: TestClient, key: SoftKey, options: dict[str, Any]) -> dict[str, Any]:
    created = api.post(
        "/account/passkeys",
        json={"name": "Celular", "credential": key.create(options)},
        headers=WEB,
    )
    assert created.status_code == 201, created.text
    return created.json()  # type: ignore[no-any-return]


def test_registration_asks_for_the_password_again(api: TestClient) -> None:
    sign_up(api)

    wrong = api.post("/account/passkeys/options", json={"password": "errada"}, headers=WEB)
    no_header = api.post("/account/passkeys/options", json={"password": PASSWORD})
    api.cookies.clear()
    logged_out = api.post("/account/passkeys/options", json={"password": PASSWORD}, headers=WEB)

    assert wrong.status_code == 403
    assert no_header.status_code == 403
    assert logged_out.status_code == 401


def test_registration_with_two_factor_also_asks_for_the_code(api: TestClient) -> None:
    sign_up(api)
    secret = turn_on_2fa(api)

    without = api.post("/account/passkeys/options", json={"password": PASSWORD}, headers=WEB)
    with_code = api.post(
        "/account/passkeys/options",
        json={"password": PASSWORD, "code": totp(secret, 1)},
        headers=WEB,
    )

    assert without.status_code == 422
    assert with_code.status_code == 200


def totp(secret: str, offset_steps: int = 0) -> str:
    generator = TOTP(secret_bytes(secret), 6, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - RFC 6238
    moment = int(datetime.now(UTC).timestamp()) + offset_steps * TIME_STEP_SECONDS
    return generator.generate(moment).decode()


def turn_on_2fa(api: TestClient) -> str:
    setup = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB).json()
    enabled = api.post("/account/2fa/enable", json={"code": totp(setup["secret"], -1)}, headers=WEB)
    assert enabled.status_code == 200
    return str(setup["secret"])


def test_passkey_is_a_strong_factor_even_with_two_factor_on(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    turn_on_2fa(api)
    api.cookies.clear()

    options, _ = login_options(api)
    entered = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert entered.status_code == 200
    assert api.get("/auth/me").status_code == 200


def test_a_login_challenge_works_only_once(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    api.cookies.clear()
    options, token = login_options(api)
    first = key.get(options)

    ok = api.post("/auth/passkey", json={"credential": first}, headers=WEB)
    api.cookies.clear()
    api.cookies.set(PASSKEY_COOKIE, token)
    replay = api.post("/auth/passkey", json={"credential": first}, headers=WEB)
    api.cookies.set(PASSKEY_COOKIE, token)
    fresh_signature = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert ok.status_code == 200
    assert replay.status_code == 401
    assert fresh_signature.status_code == 401
    assert api.get("/auth/me").status_code == 401


def test_a_failed_attempt_also_burns_the_challenge(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    api.cookies.clear()
    options, token = login_options(api)

    phished = api.post(
        "/auth/passkey",
        json={"credential": key.get(options, origin="https://outro-site.example")},
        headers=WEB,
    )
    api.cookies.set(PASSKEY_COOKIE, token)
    retry = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert phished.status_code == 401
    assert retry.status_code == 401


def test_a_registration_challenge_works_only_once(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    options = register_options(api)
    token = api.cookies[PASSKEY_COOKIE]
    add_passkey_with(api, key, options)

    api.cookies.set(PASSKEY_COOKIE, token)
    again = api.post(
        "/account/passkeys",
        json={"name": "Outra", "credential": SoftKey().create(options)},
        headers=WEB,
    )

    assert again.status_code == 400
    assert len(api.get("/account/passkeys", headers=WEB).json()) == 1


def test_an_expired_challenge_is_refused(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    api.cookies.clear()
    options, _ = login_options(api)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE passkey_challenges SET expires_at = now() - interval '1 second'")
        )

    late = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert late.status_code == 401
    assert "tempo" in late.json()["detail"]


def test_login_without_the_challenge_cookie_is_refused(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    options, _ = login_options(api)
    api.cookies.clear()

    response = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert response.status_code == 400


def test_user_verification_is_required(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    api.cookies.clear()
    options, _ = login_options(api)

    response = api.post(
        "/auth/passkey", json={"credential": key.get(options, verified=False)}, headers=WEB
    )

    assert response.status_code == 401


def test_a_sign_count_that_does_not_grow_is_refused_and_audited(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)
    api.cookies.clear()
    options, _ = login_options(api)
    assert api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB).is_success
    api.cookies.clear()
    options, _ = login_options(api)

    cloned = api.post(
        "/auth/passkey", json={"credential": key.get(options, count=key.count)}, headers=WEB
    )
    sign_in(api, ANA)

    assert cloned.status_code == 401
    assert "passkey.cloned" in actions(api)


def test_a_credential_of_someone_else_is_refused_at_login(api: TestClient) -> None:
    sign_up(api, BIA)
    bia_key = SoftKey()
    add_passkey(api, bia_key)
    sign_up(api, ANA)
    ana_key = SoftKey()
    add_passkey(api, ana_key)
    api.cookies.clear()
    options, _ = login_options(api)

    # A credencial da Ana, apresentada como se fosse da conta da Bia.
    swapped = api.post(
        "/auth/passkey",
        json={"credential": ana_key.get(options, user_handle=bia_key.user_handle)},
        headers=WEB,
    )
    sign_in(api, ANA)

    assert swapped.status_code == 401
    assert "passkey.refused" in actions(api)


def test_a_credential_of_someone_else_cannot_be_registered(api: TestClient) -> None:
    sign_up(api, ANA)
    key = SoftKey()
    add_passkey(api, key)
    ana_handle = key.user_handle
    sign_up(api, BIA)

    options = register_options(api)
    stolen = api.post(
        "/account/passkeys",
        json={"name": "Minha", "credential": key.create(options)},
        headers=WEB,
    )

    assert stolen.status_code == 400
    assert api.get("/account/passkeys", headers=WEB).json() == []
    api.cookies.clear()
    login, _ = login_options(api)
    entered = api.post(
        "/auth/passkey", json={"credential": key.get(login, user_handle=ana_handle)}, headers=WEB
    )
    assert entered.json() == {"email": ANA}  # continua sendo da Ana


def test_a_registration_challenge_of_someone_else_does_not_work(api: TestClient) -> None:
    sign_up(api, ANA)
    options = register_options(api)
    ana_token = api.cookies[PASSKEY_COOKIE]
    sign_up(api, BIA)

    api.cookies.set(PASSKEY_COOKIE, ana_token)
    response = api.post(
        "/account/passkeys",
        json={"name": "Celular", "credential": SoftKey().create(options)},
        headers=WEB,
    )

    assert response.status_code == 400
    assert api.get("/account/passkeys", headers=WEB).json() == []


def test_rename_and_remove(api: TestClient) -> None:
    sign_up(api)
    key = SoftKey()
    added = add_passkey(api, key)
    url = f"/account/passkeys/{added['id']}"

    renamed = api.patch(url, json={"name": "  Notebook   do trabalho "}, headers=WEB)
    account_like = api.patch(url, json={"name": "conta 12345-6"}, headers=WEB)
    wrong = api.post(f"{url}/remove", json={"password": "errada"}, headers=WEB)
    removed = api.post(f"{url}/remove", json={"password": PASSWORD}, headers=WEB)
    api.cookies.clear()
    options, _ = login_options(api)
    after = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert renamed.json()["name"] == "Notebook do trabalho"
    assert account_like.status_code == 422
    assert wrong.status_code == 403
    assert removed.status_code == 204
    assert after.status_code == 401
    sign_in(api, ANA)
    assert {"passkey.renamed", "passkey.removed"} <= set(actions(api))


def test_passkeys_of_someone_else_are_invisible(api: TestClient) -> None:
    sign_up(api, ANA)
    added = add_passkey(api, SoftKey())
    sign_up(api, BIA)
    url = f"/account/passkeys/{added['id']}"

    listed = api.get("/account/passkeys", headers=WEB).json()
    renamed = api.patch(url, json={"name": "Meu"}, headers=WEB)
    removed = api.post(f"{url}/remove", json={"password": PASSWORD}, headers=WEB)
    sign_in(api, ANA)

    assert listed == []
    assert renamed.status_code == 404
    assert removed.status_code == 404
    assert [p["name"] for p in api.get("/account/passkeys", headers=WEB).json()] == ["Celular"]


def test_garbage_from_the_browser_is_refused(api: TestClient) -> None:
    sign_up(api)
    add_passkey(api, SoftKey())
    api.cookies.clear()
    login_options(api)

    response = api.post("/auth/passkey", json={"credential": {"id": "x"}}, headers=WEB)

    assert response.status_code == 401


def test_a_new_password_removes_the_passkeys(api: TestClient) -> None:
    """Quem cadastrou uma passkey às escondidas perde o acesso quando a senha muda."""
    sign_up(api)
    key = SoftKey()
    add_passkey(api, key)

    changed = api.post(
        "/account/password",
        json={"current_password": PASSWORD, "new_password": "outra frase bem comprida aqui"},
        headers=WEB,
    )
    listed = api.get("/account/passkeys", headers=WEB).json()
    api.cookies.clear()
    options, _ = login_options(api)
    after = api.post("/auth/passkey", json={"credential": key.get(options)}, headers=WEB)

    assert changed.status_code == 204, changed.text
    assert listed == []
    assert after.status_code == 401


def test_the_export_lists_the_passkeys_without_the_key(api: TestClient) -> None:
    sign_up(api)
    add_passkey(api, SoftKey())

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "passkeys"
    ]

    assert [p["name"] for p in exported] == ["Celular"]
    assert set(exported[0]) == {"name", "created_at", "last_used_at", "backed_up"}


def test_login_options_are_limited_per_ip(api: TestClient) -> None:
    statuses = {api.post("/auth/passkey/options", headers=WEB).status_code for _ in range(61)}

    assert statuses == {200, 429}
