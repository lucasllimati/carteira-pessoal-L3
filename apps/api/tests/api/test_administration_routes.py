"""Administração (ADR 0033): quem abre, por quanto tempo, e o que ela nunca mostra."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from carteira import admin as server
from carteira.adapters.persistence.models import SessionRow
from carteira.api import maintenance
from carteira.api.deps import SESSION_COOKIE, app_settings
from carteira.application.administration import ACCESS_ACTIONS, AdminError
from carteira.core.backup import BackupError
from carteira.core.totp import TIME_STEP_SECONDS, secret_bytes
from conftest import freeze_route_clock

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
ANA = "ana@example.com"  # administra
BIA = "bia@example.com"
GETS = [
    "/admin/access",
    "/admin/people",
    "/admin/invites",
    "/admin/health",
    "/admin/monitor",
    "/admin/audit",
]
ACTIONS = ["/admin/backup", "/admin/sources/check", "/admin/jobs/cleanup/run"]
CSV = b"data;ticker;operacao;quantidade;preco;custos\n12/01/2026;ITSA4;compra;100;10,00;0"

_CLOCK: list[datetime] = [datetime.now(UTC)]


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    _CLOCK[0] = freeze_route_clock(monkeypatch)


def code(secret: str, offset_steps: int = 0) -> str:
    totp = TOTP(secret_bytes(secret), 6, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - RFC 6238
    return totp.generate(int(_CLOCK[0].timestamp()) + offset_steps * TIME_STEP_SECONDS).decode()


def sign_up(api: TestClient, email: str) -> str:
    api.cookies.clear()
    created = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert created.status_code == 201
    return api.cookies[SESSION_COOKIE]


def use(api: TestClient, cookie: str) -> None:
    api.cookies.clear()
    api.cookies.set(SESSION_COOKIE, cookie)


def turn_on(api: TestClient) -> str:
    setup = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB).json()
    enabled = api.post("/account/2fa/enable", json={"code": code(setup["secret"], -1)}, headers=WEB)
    assert enabled.status_code == 200
    return str(setup["secret"])


def unlock(api: TestClient, secret: str, password: str = PASSWORD) -> int:
    body = {"password": password, "code": code(secret)}
    return api.post("/admin/unlock", json=body, headers=WEB).status_code


@pytest.fixture
def ana(api: TestClient, session_factory: sessionmaker[Session]) -> tuple[str, str]:
    """(cookie, segredo do 2FA) de quem administra, com a tela ainda trancada."""
    cookie = sign_up(api, ANA)
    secret = turn_on(api)
    server.set_administrator(session_factory, ANA, allowed=True)
    return cookie, secret


def person(api: TestClient, email: str) -> dict[str, object]:
    people = api.get("/admin/people", headers=WEB).json()
    return next(p for p in people if p["email"] == email)  # type: ignore[no-any-return]


def test_whoever_is_not_an_administrator_gets_404_everywhere(api: TestClient) -> None:
    sign_up(api, BIA)
    secret = turn_on(api)

    assert {api.get(path, headers=WEB).status_code for path in GETS} == {404}
    assert unlock(api, secret) == 404
    some_id = "00000000-0000-0000-0000-000000000001"
    for path in ("reset-link", "disable-2fa", "end-sessions"):
        assert api.post(f"/admin/people/{some_id}/{path}", headers=WEB).status_code == 404
    assert api.post("/admin/invites", headers=WEB).status_code == 404
    assert {api.post(path, headers=WEB).status_code for path in ACTIONS} == {404}
    assert api.get("/auth/me").json()["admin"] is False


def test_nobody_gets_in_without_a_session(api: TestClient) -> None:
    api.cookies.clear()

    assert {api.get(path, headers=WEB).status_code for path in GETS} <= {401, 422}


def test_the_access_is_only_given_to_an_account_with_two_factor(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api, ANA)

    with pytest.raises(AdminError, match="duas etapas"):
        server.set_administrator(session_factory, ANA, allowed=True)


def test_the_screen_stays_locked_until_password_and_code(
    api: TestClient, ana: tuple[str, str]
) -> None:
    use(api, ana[0])
    locked = api.get("/admin/people", headers=WEB)

    assert (locked.status_code, locked.json()["code"]) == (403, "admin_locked")
    assert api.get("/admin/access", headers=WEB).json() == {"unlocked_until": None}
    assert api.get("/admin/monitor", headers=WEB).status_code == 403
    assert {api.post(path, headers=WEB).status_code for path in ACTIONS} == {403}
    assert unlock(api, ana[1], password="senha errada demais") == 403
    assert api.get("/admin/people", headers=WEB).status_code == 403


def test_unlocking_opens_only_this_session_and_for_a_while(
    api: TestClient, ana: tuple[str, str], session_factory: sessionmaker[Session]
) -> None:
    use(api, ana[0])
    assert unlock(api, ana[1]) == 200
    assert api.get("/admin/people", headers=WEB).status_code == 200

    # Outra sessão da mesma conta continua trancada.
    api.cookies.clear()
    api.post("/auth/login", json={"email": ANA, "password": PASSWORD}, headers=WEB)
    entered = api.post("/auth/login/2fa", json={"code": code(ana[1], 1)}, headers=WEB)
    assert entered.status_code == 200, entered.text
    assert api.get("/admin/people", headers=WEB).status_code == 403

    use(api, ana[0])
    with session_factory.begin() as db:
        db.execute(update(SessionRow).values(admin_until=datetime.now(UTC) - timedelta(minutes=1)))
    assert api.get("/admin/people", headers=WEB).status_code == 403


def test_locking_and_losing_the_access_close_the_screen(
    api: TestClient, ana: tuple[str, str], session_factory: sessionmaker[Session]
) -> None:
    use(api, ana[0])
    unlock(api, ana[1])
    assert api.post("/admin/lock", headers=WEB).status_code == 204
    assert api.get("/admin/people", headers=WEB).status_code == 403

    server.set_administrator(session_factory, ANA, allowed=False)
    assert api.get("/admin/access", headers=WEB).status_code == 404


def test_people_show_how_each_one_enters_and_nothing_financial(
    api: TestClient, ana: tuple[str, str]
) -> None:
    sign_up(api, BIA)
    turn_on(api)
    assert api.post("/imports", files={"file": ("a.csv", CSV)}, headers=WEB).status_code == 201
    use(api, ana[0])
    unlock(api, ana[1])

    bia = person(api, BIA)
    audit = api.get("/admin/audit", headers=WEB)

    assert set(bia) == {
        "id",
        "email",
        "created_at",
        "admin",
        "two_factor",
        "passkeys",
        "devices",
    }
    assert (bia["two_factor"], bia["admin"], len(bia["devices"])) == (True, False, 1)  # type: ignore[arg-type]
    assert "ITSA4" not in audit.text
    assert {row["action"] for row in audit.json()} <= ACCESS_ACTIONS
    assert (BIA, "2fa.enabled") in {(r["email"], r["action"]) for r in audit.json()}


def test_a_reset_link_works_once_and_shows_in_the_activity_of_the_person(
    api: TestClient, ana: tuple[str, str]
) -> None:
    bia_cookie = sign_up(api, BIA)
    use(api, ana[0])
    unlock(api, ana[1])
    made = api.post(f"/admin/people/{person(api, BIA)['id']}/reset-link", headers=WEB)
    assert made.status_code == 201
    assert made.headers["cache-control"] == "no-store"

    use(api, bia_cookie)
    actions = [e["action"] for e in api.get("/account/activity", headers=WEB).json()]
    assert "password.reset_link" in actions
    body = {"token": made.json()["token"], "new_password": "girassol telhado caneca azul"}
    assert api.post("/auth/password/reset", json=body, headers=WEB).status_code == 204
    assert api.post("/auth/password/reset", json=body, headers=WEB).status_code != 204

    # A atividade de quem administra não guarda o e-mail da outra pessoa.
    use(api, ana[0])
    assert BIA not in api.get("/account/activity", headers=WEB).text


def test_turning_off_the_second_step_ends_the_sessions_of_the_person(
    api: TestClient, ana: tuple[str, str]
) -> None:
    bia_cookie = sign_up(api, BIA)
    turn_on(api)
    use(api, ana[0])
    unlock(api, ana[1])
    path = f"/admin/people/{person(api, BIA)['id']}"

    assert api.post(f"{path}/disable-2fa", headers=WEB).status_code == 204
    assert api.post(f"{path}/disable-2fa", headers=WEB).status_code == 409  # já está desligada
    assert person(api, BIA)["two_factor"] is False

    use(api, bia_cookie)
    assert api.get("/auth/me").status_code == 401


def test_ending_the_sessions_says_how_many(api: TestClient, ana: tuple[str, str]) -> None:
    bia_cookie = sign_up(api, BIA)
    use(api, ana[0])
    unlock(api, ana[1])

    ended = api.post(f"/admin/people/{person(api, BIA)['id']}/end-sessions", headers=WEB)

    assert ended.json() == {"ended": 1}
    use(api, bia_cookie)
    assert api.get("/auth/me").status_code == 401


def test_the_screen_never_acts_on_an_administrator(api: TestClient, ana: tuple[str, str]) -> None:
    """Uma sessão roubada não troca a senha nem o 2FA de quem administra."""
    use(api, ana[0])
    unlock(api, ana[1])
    path = f"/admin/people/{person(api, ANA)['id']}"

    for action in ("reset-link", "disable-2fa", "end-sessions"):
        assert api.post(f"{path}/{action}", headers=WEB).status_code == 409
    assert api.get("/auth/me").status_code == 200


def test_invites_are_created_listed_and_cancelled(api: TestClient, ana: tuple[str, str]) -> None:
    use(api, ana[0])
    unlock(api, ana[1])
    token = api.post("/admin/invites", headers=WEB).json()["token"]

    [invite] = api.get("/admin/invites", headers=WEB).json()
    assert token not in str(invite)
    assert api.delete(f"/admin/invites/{invite['code']}", headers=WEB).status_code == 204
    assert api.get("/admin/invites", headers=WEB).json() == []
    assert api.delete(f"/admin/invites/{invite['code']}", headers=WEB).status_code == 404


@pytest.fixture
def folder(api: TestClient, tmp_path: Path) -> Iterator[Path]:
    base = api.app.state.settings  # type: ignore[attr-defined]
    changed = base.model_copy(update={"backup_dir": str(tmp_path)})
    api.app.dependency_overrides[app_settings] = lambda: changed  # type: ignore[attr-defined]
    yield tmp_path
    api.app.dependency_overrides.pop(app_settings, None)  # type: ignore[attr-defined]


def test_health_tells_the_state_without_the_folder(
    api: TestClient, ana: tuple[str, str], folder: Path
) -> None:
    (folder / "carteira-20260301T030000Z.dump.age").write_bytes(b"x")
    use(api, ana[0])
    unlock(api, ana[1])

    health = api.get("/admin/health", headers=WEB)

    assert health.json()["database_current"] is True
    assert health.json()["last_backup_at"] == "2026-03-01T03:00:00Z"
    assert str(folder) not in health.text


def test_a_backup_runs_and_is_recorded(
    api: TestClient, ana: tuple[str, str], folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O `docker` e o `pg_dump` ficam de fora: aqui vale a rota."""

    def fake(*_args: object, **_kwargs: object) -> tuple[Path, None]:
        written = folder / "carteira-20260301T030000Z.dump.age"
        written.write_bytes(b"x")
        return written, None

    monkeypatch.setattr(server, "check_hash_key", lambda *_a: None)
    monkeypatch.setattr(server, "run_backup", fake)
    use(api, ana[0])
    unlock(api, ana[1])

    done = api.post("/admin/backup", headers=WEB)

    assert done.json() == {"last_backup_at": "2026-03-01T03:00:00Z", "copied": None}
    assert "admin.backup" in api.get("/admin/audit", headers=WEB).text


def test_a_failed_backup_explains_and_frees_the_turn(
    api: TestClient, ana: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_args: object, **_kwargs: object) -> None:
        raise BackupError("O comando docker não foi encontrado.")

    monkeypatch.setattr(server, "check_hash_key", lambda *_a: None)
    monkeypatch.setattr(server, "run_backup", broken)
    use(api, ana[0])
    unlock(api, ana[1])

    for _ in range(2):  # a trava é devolvida depois da falha
        failed = api.post("/admin/backup", headers=WEB)
        assert (failed.status_code, failed.json()["detail"]) == (
            409,
            "O comando docker não foi encontrado.",
        )


def test_the_monitor_shows_the_server_and_nothing_of_the_people(
    api: TestClient, ana: tuple[str, str]
) -> None:
    use(api, ana[0])
    unlock(api, ana[1])
    api.get("/assets/ZZZZ11/history?segredo=1", headers=WEB)

    answer = api.get("/admin/monitor", headers=WEB)

    assert answer.status_code == 200
    found = answer.json()
    assert found["database"]["size_bytes"] > 0
    assert 0 < found["database"]["connections"] <= found["database"]["max_connections"]
    assert len(found["database"]["tables"]) == 8
    assert len(found["hours"]) == 24
    assert any(r["route"] == "/admin/unlock" for r in found["routes"])
    for private in ("ZZZZ11", "segredo", ANA):
        assert private not in answer.text


def test_a_job_runs_now_and_is_recorded(
    api: TestClient, ana: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    use(api, ana[0])
    unlock(api, ana[1])
    assert api.post("/admin/jobs/cleanup/run", headers=WEB).status_code == 204
    assert api.post("/admin/jobs/outra/run", headers=WEB).status_code == 422
    assert "admin.job_run" in {e["action"] for e in api.get("/admin/audit", headers=WEB).json()}

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("segredo")

    monkeypatch.setattr(maintenance, "purge_expired_auth", broken)
    failed = api.post("/admin/jobs/cleanup/run", headers=WEB)
    assert failed.status_code == 503
    assert "segredo" not in failed.text
    jobs = {j["name"]: j for j in api.get("/admin/monitor", headers=WEB).json()["jobs"]}
    assert jobs["cleanup"]["failed_with"] == "RuntimeError"
