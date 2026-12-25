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
    assert api.get("/auth/me").json() == {
        "email": "ana@example.com",
        "two_factor": False,
        "two_factor_setup_required": False,
        "admin": False,
    }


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


def test_first_account_can_register_without_the_flag_but_not_a_second(
    session_factory: object,
) -> None:
    from carteira.api.deps import get_session_factory  # noqa: PLC0415
    from carteira.api.main import create_app  # noqa: PLC0415
    from conftest import make_settings  # noqa: PLC0415

    settings = make_settings()
    settings.allow_registration = False
    app = create_app(settings)
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    client = TestClient(app)
    first = {"email": "ana@example.com", "password": PASSWORD}
    second = {"email": "bia@example.com", "password": PASSWORD}

    assert client.post("/auth/register", json=first, headers=WEB).status_code == 201
    client.cookies.clear()
    assert client.post("/auth/register", json=second, headers=WEB).status_code == 403


def test_lockout_is_per_email_and_ip_so_others_can_still_log_in(api: TestClient) -> None:
    from carteira.api.deps import client_ip  # noqa: PLC0415

    register(api)
    api.cookies.clear()
    wrong = {"email": "ana@example.com", "password": "x" * 20}
    api.app.dependency_overrides[client_ip] = lambda: "203.0.113.9"  # type: ignore[attr-defined]
    for _ in range(6):
        api.post("/auth/login", json=wrong, headers=WEB)

    api.app.dependency_overrides[client_ip] = lambda: "198.51.100.7"  # type: ignore[attr-defined]
    ok = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )

    assert ok.status_code == 200


def test_password_spraying_from_one_ip_is_throttled(api: TestClient) -> None:
    from carteira.api.throttle import MAX_FAILURES_PER_IP  # noqa: PLC0415

    statuses = [
        api.post(
            "/auth/login", json={"email": f"user{i}@example.com", "password": "x" * 20}, headers=WEB
        ).status_code
        for i in range(MAX_FAILURES_PER_IP + 1)
    ]

    assert statuses[-1] == 429


def test_password_hashing_concurrency_is_bounded(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.core import security  # noqa: PLC0415

    monkeypatch.setattr(security, "HASH_WAIT_SECONDS", 0.05)
    monkeypatch.setattr(security, "_hash_slots", __import__("threading").BoundedSemaphore(1))
    security._hash_slots.acquire()
    try:
        response = api.post(
            "/auth/login", json={"email": "ana@example.com", "password": "x" * 20}, headers=WEB
        )
    finally:
        security._hash_slots.release()

    assert response.status_code == 503


def test_session_cookie_is_secure_behind_an_https_proxy(api: TestClient) -> None:
    header = api.post(
        "/auth/register",
        json={"email": "ana@example.com", "password": PASSWORD},
        headers={**WEB, "x-forwarded-proto": "https"},
    ).headers["set-cookie"]

    assert "secure" in header.lower()


@pytest.mark.parametrize("email", ["ana\x00@example.com", "ana\u202e@example.com"])
def test_control_characters_in_email_are_rejected(api: TestClient, email: str) -> None:
    assert register(api, email=email).status_code == 422  # type: ignore[attr-defined]


def test_ip_over_its_limit_does_not_create_new_keys(api: TestClient) -> None:
    throttle = api.app.state.login_throttle  # type: ignore[attr-defined]
    for index in range(25):
        api.post(
            "/auth/login",
            json={"email": f"spray{index}@example.com", "password": "y" * 20},
            headers=WEB,
        )

    # 20 pares (e-mail, IP) + a chave do IP; os 5 pedidos já bloqueados não somam nada
    assert throttle.tracked_keys() == 21


def _closed_client(session_factory: object) -> TestClient:
    from carteira.api.deps import get_session_factory  # noqa: PLC0415
    from carteira.api.main import create_app  # noqa: PLC0415
    from conftest import make_settings  # noqa: PLC0415

    settings = make_settings()
    settings.allow_registration = False
    app = create_app(settings)
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    client = TestClient(app)
    first = {"email": "ana@example.com", "password": PASSWORD}
    assert client.post("/auth/register", json=first, headers=WEB).status_code == 201
    client.cookies.clear()
    return client


def _invite(session_factory: object) -> str:
    from carteira.admin import issue_invite  # noqa: PLC0415

    link = issue_invite(session_factory, base_url="http://localhost:3000")  # type: ignore[arg-type]
    return link.split("#convite=")[1]


def test_an_invite_opens_one_account_where_registration_is_closed(
    session_factory: object,
) -> None:
    client = _closed_client(session_factory)
    token = _invite(session_factory)
    body = {"email": "bia@example.com", "password": PASSWORD, "invite": token}

    assert client.post("/auth/register", json=body, headers=WEB).status_code == 201
    client.cookies.clear()
    again = {**body, "email": "caio@example.com"}
    assert client.post("/auth/register", json=again, headers=WEB).status_code == 403


def test_a_wrong_invite_is_refused_and_a_taken_email_keeps_the_invite(
    session_factory: object,
) -> None:
    client = _closed_client(session_factory)
    token = _invite(session_factory)
    wrong = {"email": "bia@example.com", "password": PASSWORD, "invite": "x" * 40}
    taken = {"email": "ana@example.com", "password": PASSWORD, "invite": token}
    fine = {"email": "bia@example.com", "password": PASSWORD, "invite": token}

    assert client.post("/auth/register", json=wrong, headers=WEB).status_code == 403
    assert client.post("/auth/register", json=taken, headers=WEB).status_code == 409
    assert client.post("/auth/register", json=fine, headers=WEB).status_code == 201


def test_an_expired_invite_is_refused(session_factory: object) -> None:
    from datetime import UTC, datetime, timedelta  # noqa: PLC0415

    from carteira.admin import issue_invite  # noqa: PLC0415

    client = _closed_client(session_factory)
    old = datetime.now(UTC) - timedelta(days=8)
    link = issue_invite(session_factory, base_url="http://localhost:3000", now=old)  # type: ignore[arg-type]
    body = {"email": "bia@example.com", "password": PASSWORD, "invite": link.split("=")[1]}

    assert client.post("/auth/register", json=body, headers=WEB).status_code == 403


def test_the_invite_is_stored_only_as_a_hash(session_factory: object) -> None:
    from sqlalchemy import text  # noqa: PLC0415

    token = _invite(session_factory)

    with session_factory.begin() as session:  # type: ignore[attr-defined]
        stored = session.execute(text("SELECT token_hash FROM invites")).scalars().all()

    from carteira.core.security import hash_token  # noqa: PLC0415

    assert token not in stored
    assert hash_token(token) in stored


def _client_with(
    session_factory: object, *, trust: bool, peer: str = "127.0.0.1", funnel: bool = False
) -> TestClient:
    from carteira.api.deps import get_session_factory  # noqa: PLC0415
    from carteira.api.main import create_app  # noqa: PLC0415
    from conftest import make_settings  # noqa: PLC0415

    settings = make_settings()
    settings.trust_cloudflare_ip = trust
    settings.trust_tailscale_ip = funnel
    app = create_app(settings)
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    return TestClient(app, client=(peer, 50000))


def _lockout_after(client: TestClient, header_ips: list[str]) -> list[int]:
    wrong = {"email": "ana@example.com", "password": "x" * 20}
    return [
        client.post("/auth/login", json=wrong, headers={**WEB, "CF-Connecting-IP": ip}).status_code
        for ip in header_ips
    ]


def test_the_cloudflare_ip_is_ignored_unless_the_setting_is_on(session_factory: object) -> None:
    client = _client_with(session_factory, trust=False)

    codes = _lockout_after(client, [f"203.0.113.{n}" for n in range(1, 30)])

    # Todo pedido conta como o mesmo IP: o limite por IP acaba chegando.
    assert 429 in codes


def test_with_the_setting_on_each_real_ip_has_its_own_limit(session_factory: object) -> None:
    client = _client_with(session_factory, trust=True)

    codes = _lockout_after(client, [f"203.0.113.{n}" for n in range(1, 30)])

    assert 429 not in codes


def test_a_bad_cloudflare_header_falls_back_to_the_connection(session_factory: object) -> None:
    client = _client_with(session_factory, trust=True)

    codes = _lockout_after(client, ["not-an-ip"] * 29)

    assert 429 in codes


def test_the_cloudflare_header_is_ignored_from_a_peer_outside_the_loopback(
    session_factory: object,
) -> None:
    client = _client_with(session_factory, trust=True, peer="198.51.100.20")

    codes = _lockout_after(client, [f"203.0.113.{n}" for n in range(1, 30)])

    assert 429 in codes


def test_ipv6_addresses_of_the_same_prefix_share_one_limit(session_factory: object) -> None:
    client = _client_with(session_factory, trust=True)

    codes = _lockout_after(client, [f"2001:db8:1:2::{n:x}" for n in range(1, 30)])

    assert 429 in codes


def _funnel_attempts(client: TestClient, forwarded: list[str]) -> list[int]:
    wrong = {"email": "ana@example.com", "password": "x" * 20}
    return [
        client.post("/auth/login", json=wrong, headers={**WEB, "X-Forwarded-For": ip}).status_code
        for ip in forwarded
    ]


def test_behind_the_funnel_each_real_ip_has_its_own_limit(session_factory: object) -> None:
    client = _client_with(session_factory, trust=False, funnel=True)

    codes = _funnel_attempts(client, [f"203.0.113.{n}, 127.0.0.1" for n in range(1, 30)])

    assert 429 not in codes


@pytest.mark.parametrize(
    ("funnel", "peer", "template"),
    [
        (False, "127.0.0.1", "203.0.113.{n}"),  # sem o túnel, o header é de quem chama
        (True, "198.51.100.20", "203.0.113.{n}"),  # não veio do túnel desta máquina
        (True, "127.0.0.1", "203.0.113.{n}, 198.51.100.7"),  # só a última parte vale
        (True, "127.0.0.1", "lixo-{n}"),
    ],
)
def test_a_forged_forwarded_for_does_not_escape_the_limit(
    session_factory: object, *, funnel: bool, peer: str, template: str
) -> None:
    client = _client_with(session_factory, trust=False, funnel=funnel, peer=peer)

    codes = _funnel_attempts(client, [template.format(n=n) for n in range(1, 30)])

    assert 429 in codes


def test_the_invite_list_and_revoke_follow_each_state(session_factory: object) -> None:
    from carteira.admin import list_invites, revoke_invite  # noqa: PLC0415
    from carteira.application.invites import InviteRevocationError  # noqa: PLC0415

    token = _invite(session_factory)
    from carteira.core.security import hash_token  # noqa: PLC0415

    code = hash_token(token)[:8]

    assert f"{code}" in list_invites(session_factory)  # type: ignore[arg-type]
    assert "pendente" in list_invites(session_factory)  # type: ignore[arg-type]
    with pytest.raises(InviteRevocationError):
        revoke_invite(session_factory, "abc")  # type: ignore[arg-type]
    revoke_invite(session_factory, code)  # type: ignore[arg-type]
    assert code not in list_invites(session_factory)  # type: ignore[arg-type]
    with pytest.raises(InviteRevocationError):
        revoke_invite(session_factory, code)  # type: ignore[arg-type]


def test_a_revoked_invite_cannot_open_an_account(session_factory: object) -> None:
    from carteira.admin import revoke_invite  # noqa: PLC0415
    from carteira.core.security import hash_token  # noqa: PLC0415

    client = _closed_client(session_factory)
    token = _invite(session_factory)
    revoke_invite(session_factory, hash_token(token)[:8])  # type: ignore[arg-type]
    body = {"email": "bia@example.com", "password": PASSWORD, "invite": token}

    assert client.post("/auth/register", json=body, headers=WEB).status_code == 403


def test_using_an_invite_is_audited_on_the_new_account(session_factory: object) -> None:
    from sqlalchemy import text  # noqa: PLC0415

    client = _closed_client(session_factory)
    token = _invite(session_factory)
    body = {"email": "bia@example.com", "password": PASSWORD, "invite": token}
    assert client.post("/auth/register", json=body, headers=WEB).status_code == 201

    with session_factory.begin() as session:  # type: ignore[attr-defined]
        found = session.execute(
            text(
                "SELECT count(*) FROM audit_events a JOIN users u ON u.id = a.user_id "
                "WHERE u.email = 'bia@example.com' AND a.action = 'account.created'"
            )
        ).scalar()

    assert found == 1


def test_cleanup_removes_only_what_is_no_longer_useful(session_factory: object) -> None:
    from datetime import UTC, datetime, timedelta  # noqa: PLC0415

    from carteira.admin import cleanup, list_invites  # noqa: PLC0415
    from carteira.core.security import hash_token  # noqa: PLC0415

    token = _invite(session_factory)
    code = hash_token(token)[:8]

    now = datetime.now(UTC)
    # Hoje: o convite pendente fica; nada vence ainda.
    assert "convites" in cleanup(session_factory, audit_days=730, now=now)  # type: ignore[arg-type]
    assert code in list_invites(session_factory)  # type: ignore[arg-type]
    # Daqui a 40 dias o convite venceu há mais de 30: sai.
    cleanup(session_factory, audit_days=730, now=now + timedelta(days=40))  # type: ignore[arg-type]
    assert code not in list_invites(session_factory)  # type: ignore[arg-type]
