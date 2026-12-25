"""Aparelhos conectados: listar, desconectar um e renovar pelo uso (banco real)."""

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from carteira.core.security import hash_token

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
COOKIE = "carteira_session"
CHROME = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0.0.0 Safari/537.36"
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Safari/604.1"


def enter(api: TestClient, email: str, agent: str, *, new: bool = False) -> str:
    api.cookies.clear()
    path = "/auth/register" if new else "/auth/login"
    body = {"email": email, "password": PASSWORD}
    response = api.post(path, json=body, headers={**WEB, "user-agent": agent})
    assert response.status_code == (201 if new else 200)
    return str(api.cookies.get(COOKIE))


def use(api: TestClient, token: str) -> None:
    api.cookies.clear()
    api.cookies.set(COOKIE, token)


def devices(api: TestClient) -> list[dict[str, object]]:
    response = api.get("/account/sessions", headers=WEB)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def revoke(api: TestClient, session_id: object, password: str = PASSWORD) -> int:
    return api.post(
        f"/account/sessions/{session_id}/revoke", json={"password": password}, headers=WEB
    ).status_code


def test_lists_my_devices_without_the_token_or_the_raw_user_agent(
    api: TestClient, engine: Engine
) -> None:
    first = enter(api, "ana@example.com", CHROME, new=True)
    second = enter(api, "ana@example.com", IPHONE)

    items = devices(api)

    assert {item["device"] for item in items} == {"Chrome no Windows", "Safari no iPhone"}
    assert [item["device"] for item in items if item["current"]] == ["Safari no iPhone"]
    raw = api.get("/account/sessions", headers=WEB).text
    for secret in (first, second, hash_token(first), hash_token(second), "Mozilla"):
        assert secret not in raw
    with engine.connect() as connection:
        stored = connection.execute(text("SELECT device FROM sessions")).scalars().all()
    assert all(value is not None and "Mozilla" not in value for value in stored)


def test_disconnects_one_device_and_keeps_the_others(api: TestClient) -> None:
    old = enter(api, "ana@example.com", CHROME, new=True)
    third = enter(api, "ana@example.com", CHROME)
    mine = enter(api, "ana@example.com", IPHONE)
    use(api, old)
    target = next(item["id"] for item in devices(api) if item["current"])
    use(api, mine)

    assert revoke(api, target) == 204

    use(api, old)
    assert api.get("/auth/me").status_code == 401
    for token in (third, mine):
        use(api, token)
        assert api.get("/auth/me").status_code == 200
    actions = [event["action"] for event in api.get("/account/activity", headers=WEB).json()]
    assert "sessions.revoked" in actions


def test_wrong_password_disconnects_nobody(api: TestClient) -> None:
    old = enter(api, "ana@example.com", CHROME, new=True)
    enter(api, "ana@example.com", IPHONE)
    target = next(item["id"] for item in devices(api) if not item["current"])

    assert revoke(api, target, "senha errada demais") == 403

    use(api, old)
    assert api.get("/auth/me").status_code == 200


def test_my_own_session_is_not_disconnected_here(api: TestClient) -> None:
    enter(api, "ana@example.com", CHROME, new=True)

    assert revoke(api, devices(api)[0]["id"]) == 404
    assert api.get("/auth/me").status_code == 200


def test_another_persons_session_is_invisible_and_survives(api: TestClient) -> None:
    ana = enter(api, "ana@example.com", CHROME, new=True)
    ana_session = devices(api)[0]["id"]
    enter(api, "bia@example.com", IPHONE, new=True)

    assert ana_session not in {item["id"] for item in devices(api)}
    assert revoke(api, ana_session) == 404

    use(api, ana)
    assert api.get("/auth/me").status_code == 200


def _shift(engine: Engine, column: str, interval: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(f"UPDATE sessions SET {column} = now() + CAST(:i AS interval)"),  # noqa: S608
            {"i": interval},
        )


def _times(engine: Engine) -> tuple[datetime, datetime, datetime]:
    with engine.connect() as connection:
        row = connection.execute(text("SELECT now(), last_seen_at, expires_at FROM sessions")).one()
    return row[0], row[1], row[2]


def test_use_renews_a_session_near_its_end(api: TestClient, engine: Engine) -> None:
    enter(api, "ana@example.com", CHROME, new=True)
    _shift(engine, "last_seen_at", "-13 days")
    _shift(engine, "expires_at", "1 day")

    assert api.get("/auth/me").status_code == 200

    now, seen, expires = _times(engine)
    assert now - seen < timedelta(minutes=1)
    assert timedelta(days=13, hours=23) < expires - now <= timedelta(days=14)


def test_recent_use_is_not_written_again(api: TestClient, engine: Engine) -> None:
    enter(api, "ana@example.com", CHROME, new=True)
    _shift(engine, "last_seen_at", "-30 minutes")
    before = _times(engine)[1:]

    assert api.get("/auth/me").status_code == 200

    assert _times(engine)[1:] == before


def test_use_never_goes_past_ninety_days_from_the_login(api: TestClient, engine: Engine) -> None:
    enter(api, "ana@example.com", CHROME, new=True)
    _shift(engine, "created_at", "-89 days")
    _shift(engine, "last_seen_at", "-2 days")

    assert api.get("/auth/me").status_code == 200

    now, _, expires = _times(engine)
    assert timedelta(hours=23) < expires - now <= timedelta(days=1)


def test_an_expired_session_is_not_revived(api: TestClient, engine: Engine) -> None:
    enter(api, "ana@example.com", CHROME, new=True)
    _shift(engine, "last_seen_at", "-15 days")
    _shift(engine, "expires_at", "-1 minute")

    assert api.get("/auth/me").status_code == 401
    assert api.get("/auth/me").status_code == 401
