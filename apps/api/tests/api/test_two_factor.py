"""Verificação em duas etapas: cadastro, login em duas etapas, recuperação e limites."""

import hashlib
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.repositories import TwoFactorRepository
from carteira.admin import disable_two_factor
from carteira.application.administration import AdminError
from carteira.application.two_factor import MAX_FAILED_CODES_PER_HOUR
from carteira.core.totp import TIME_STEP_SECONDS, secret_bytes
from conftest import freeze_route_clock

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
EMAIL = "ana@example.com"
OTHER = "bia@example.com"


_CLOCK: list[datetime] = [datetime.now(UTC)]


@pytest.fixture(autouse=True)
def _frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """O código do TOTP e o servidor no mesmo instante, longe da virada do passo."""
    _CLOCK[0] = freeze_route_clock(monkeypatch)


def code(secret: str, offset_steps: int = 0) -> str:
    totp = TOTP(secret_bytes(secret), 6, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - RFC 6238
    return totp.generate(int(_CLOCK[0].timestamp()) + offset_steps * TIME_STEP_SECONDS).decode()


def sign_up(api: TestClient) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": EMAIL, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def turn_on(api: TestClient) -> tuple[str, list[str]]:
    setup = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    enabled = api.post("/account/2fa/enable", json={"code": code(secret, -1)}, headers=WEB)
    assert enabled.status_code == 200
    return secret, enabled.json()["recovery_codes"]


def password_step(api: TestClient) -> dict[str, object]:
    api.cookies.clear()
    response = api.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 200
    return response.json()  # type: ignore[no-any-return]


def test_setup_needs_the_password_and_returns_a_qr(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/account/2fa", headers=WEB).json() == {
        "enabled": False,
        "recovery_codes_left": 0,
    }
    wrong = api.post("/account/2fa/setup", json={"password": "errada"}, headers=WEB)
    setup = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB).json()

    assert wrong.status_code == 403
    assert "uri" not in setup  # o segredo vai uma vez só, no campo que a tela usa
    assert setup["qr_data_uri"].startswith("data:image/svg+xml")
    assert len(secret_bytes(setup["secret"])) == 20


def test_wrong_code_does_not_turn_it_on(api: TestClient) -> None:
    sign_up(api)
    api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB)

    response = api.post("/account/2fa/enable", json={"code": "000000"}, headers=WEB)

    assert response.status_code == 422
    assert api.get("/account/2fa", headers=WEB).json()["enabled"] is False


def test_login_needs_the_code_once_it_is_on(api: TestClient) -> None:
    sign_up(api)
    secret, codes = turn_on(api)

    first = password_step(api)

    assert first == {"email": None, "two_factor_required": True}
    assert api.get("/auth/me").status_code == 401  # sem sessão ainda
    assert api.post("/auth/login/2fa", json={"code": "000000"}, headers=WEB).status_code == 401
    ok = api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB)
    assert ok.status_code == 200
    assert ok.json() == {"email": EMAIL}
    assert api.get("/auth/me").status_code == 200
    assert len(codes) == 10


def test_the_same_code_does_not_work_twice(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)
    current = code(secret)

    password_step(api)
    assert api.post("/auth/login/2fa", json={"code": current}, headers=WEB).status_code == 200
    password_step(api)
    again = api.post("/auth/login/2fa", json={"code": current}, headers=WEB)

    assert again.status_code == 401


def test_a_recovery_code_works_once_and_is_audited(api: TestClient) -> None:
    sign_up(api)
    _, codes = turn_on(api)

    password_step(api)
    used = api.post("/auth/login/2fa", json={"code": codes[0].lower()}, headers=WEB)
    assert used.status_code == 200
    left = api.get("/account/2fa", headers=WEB).json()["recovery_codes_left"]
    activity = [a["action"] for a in api.get("/account/activity", headers=WEB).json()]
    password_step(api)
    again = api.post("/auth/login/2fa", json={"code": codes[0]}, headers=WEB)

    assert left == 9
    assert "2fa.recovery_used" in activity
    assert again.status_code == 401


def test_the_challenge_dies_after_five_wrong_codes(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)
    password_step(api)

    for _ in range(5):
        api.post("/auth/login/2fa", json={"code": "000000"}, headers=WEB)
    response = api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB)

    assert response.status_code == 401
    assert response.json()["code"] == "challenge_expired"


def test_second_step_without_a_challenge_is_refused(api: TestClient) -> None:
    sign_up(api)
    api.cookies.clear()

    response = api.post("/auth/login/2fa", json={"code": "123456"}, headers=WEB)

    assert response.status_code == 401
    assert response.json()["code"] == "challenge_expired"


def test_turning_it_on_ends_the_other_sessions(api: TestClient) -> None:
    sign_up(api)
    mine = api.cookies.get("carteira_session")
    other = api.post("/auth/login", json={"email": EMAIL, "password": PASSWORD}, headers=WEB)
    stale = other.cookies.get("carteira_session")
    api.cookies.clear()
    api.cookies.set("carteira_session", mine or "")

    turn_on(api)
    still_mine = api.get("/auth/me").status_code
    api.cookies.clear()
    api.cookies.set("carteira_session", stale or "")

    assert still_mine == 200
    assert api.get("/auth/me").status_code == 401


def test_disable_needs_password_and_code(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)

    no_code = api.post(
        "/account/2fa/disable", json={"password": PASSWORD, "code": "000000"}, headers=WEB
    )
    off = api.post(
        "/account/2fa/disable", json={"password": PASSWORD, "code": code(secret, 1)}, headers=WEB
    )

    assert no_code.status_code == 422
    assert off.status_code == 204
    assert password_step(api) == {"email": EMAIL, "two_factor_required": False}


def test_the_secret_is_encrypted_at_rest_and_never_exported(
    api: TestClient, engine: Engine
) -> None:
    sign_up(api)
    secret, codes = turn_on(api)

    with engine.connect() as connection:
        stored = connection.scalar(text("SELECT secret FROM user_totp"))
        hashes = connection.scalars(text("SELECT code_hash FROM user_recovery_codes")).all()
    exported = api.post(
        "/account/export", json={"password": PASSWORD, "code": code(secret)}, headers=WEB
    ).text

    assert secret.encode() not in bytes(stored)
    assert all(c.replace("-", "") not in h for c in codes for h in hashes)
    # HMAC com chave derivada da mestra: o SHA-256 puro do código não aparece no banco.
    plain = {hashlib.sha256(c.replace("-", "").encode()).hexdigest() for c in codes}
    assert plain.isdisjoint(hashes)
    assert secret not in exported
    again = api.post(
        "/account/export", json={"password": PASSWORD, "code": code(secret, 1)}, headers=WEB
    )
    assert again.json()["two_factor"] == {"enabled": True}
    assert codes[0] not in exported


def test_without_the_master_key_setup_explains_instead_of_failing(api: TestClient) -> None:
    sign_up(api)
    settings = api.app.state.settings  # type: ignore[attr-defined]
    original = settings.app_master_key
    settings.app_master_key = SecretStr("")
    try:
        response = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB)
    finally:
        settings.app_master_key = original

    assert response.status_code == 503
    assert "APP_MASTER_KEY" in response.json()["detail"]


def test_wrong_codes_are_capped_per_person_across_challenges(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)

    # Cada login abre um desafio novo (5 tentativas), mas a conta da pessoa soma todos.
    statuses = []
    for _ in range(3):
        password_step(api)
        statuses += [
            api.post("/auth/login/2fa", json={"code": "000000"}, headers=WEB).status_code
            for _ in range(4)
        ]
    password_step(api)
    blocked = api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB)

    assert statuses.count(401) == MAX_FAILED_CODES_PER_HOUR
    assert statuses[MAX_FAILED_CODES_PER_HOUR:] == [429, 429]
    assert blocked.status_code == 429


def test_wrong_codes_show_up_in_the_activity(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)
    password_step(api)
    api.post("/auth/login/2fa", json={"code": "000000"}, headers=WEB)

    ok = api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB)
    actions = [a["action"] for a in api.get("/account/activity", headers=WEB).json()]

    assert ok.status_code == 200
    assert "2fa.code_failed" in actions


def test_requests_without_a_challenge_do_not_spend_the_ip_quota(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)
    api.cookies.clear()
    for _ in range(25):
        api.post("/auth/login/2fa", json={"code": "123456"}, headers=WEB)

    password_step(api)
    response = api.post("/auth/login/2fa", json={"code": code(secret)}, headers=WEB)

    assert response.status_code == 200


def test_sensitive_actions_ask_for_the_code_once_it_is_on(api: TestClient) -> None:
    sign_up(api)
    _, codes = turn_on(api)

    revoke_without = api.post(
        "/account/sessions/revoke-others", json={"password": PASSWORD}, headers=WEB
    )
    delete_without = api.post(
        "/account/delete", json={"password": PASSWORD, "confirmation": "APAGAR"}, headers=WEB
    )
    revoke_with = api.post(
        "/account/sessions/revoke-others",
        json={"password": PASSWORD, "code": codes[0]},
        headers=WEB,
    )

    assert revoke_without.status_code == 422
    assert "código" in revoke_without.json()["detail"]
    assert delete_without.status_code == 422
    assert revoke_with.status_code == 200


def test_the_export_asks_for_the_code_once_it_is_on(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)

    without = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)
    wrong = api.post("/account/export", json={"password": PASSWORD, "code": "000000"}, headers=WEB)
    right = api.post(
        "/account/export", json={"password": PASSWORD, "code": code(secret)}, headers=WEB
    )

    assert without.status_code == 422
    assert "código" in without.json()["detail"]
    assert "account" not in without.text
    assert wrong.status_code == 422
    assert right.status_code == 200
    assert right.json()["account"]["email"] == EMAIL


def test_the_export_still_needs_the_password_with_the_right_code(api: TestClient) -> None:
    sign_up(api)
    secret, _ = turn_on(api)

    response = api.post(
        "/account/export", json={"password": "senha errada", "code": code(secret)}, headers=WEB
    )

    assert response.status_code == 403
    assert "account" not in response.text


def test_deleting_the_account_removes_the_two_factor_data(api: TestClient, engine: Engine) -> None:
    sign_up(api)
    _, codes = turn_on(api)
    mine = api.cookies.get("carteira_session")
    password_step(api)  # deixa um desafio aberto
    api.cookies.clear()
    api.cookies.set("carteira_session", mine or "")

    deleted = api.post(
        "/account/delete",
        json={"password": PASSWORD, "confirmation": "APAGAR", "code": codes[0]},
        headers=WEB,
    )

    assert deleted.status_code == 204
    with engine.connect() as connection:
        for table in ("user_totp", "user_recovery_codes", "login_challenges"):
            assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608


def test_two_factor_belongs_only_to_its_owner(api: TestClient) -> None:
    sign_up(api)
    turn_on(api)
    password_step(api)
    ana_challenge = api.cookies.get("carteira_2fa")
    api.cookies.clear()
    api.post("/auth/register", json={"email": OTHER, "password": PASSWORD}, headers=WEB)

    bia_status = api.get("/account/2fa", headers=WEB).json()
    api.cookies.clear()
    bia_login = api.post("/auth/login", json={"email": OTHER, "password": PASSWORD}, headers=WEB)
    api.cookies.set("carteira_2fa", ana_challenge or "")
    # O desafio da Ana só abre a sessão da Ana: com um código errado, nada abre.
    wrong = api.post("/auth/login/2fa", json={"code": "000000"}, headers=WEB)

    assert bia_status == {"enabled": False, "recovery_codes_left": 0}
    assert bia_login.json() == {"email": OTHER, "two_factor_required": False}
    assert wrong.status_code == 401


def test_who_never_missed_a_code_never_gets_429(api: TestClient) -> None:
    sign_up(api)
    _, codes = turn_on(api)

    for _ in range(3):
        renewed = api.post(
            "/account/2fa/recovery-codes",
            json={"password": PASSWORD, "code": codes[0]},
            headers=WEB,
        )
        assert renewed.status_code == 200
        codes = renewed.json()["recovery_codes"]
    off = api.post(
        "/account/2fa/disable", json={"password": PASSWORD, "code": codes[0]}, headers=WEB
    )

    assert off.status_code == 204
    turn_on(api)  # mais duas operações: setup e enable


def test_secret_responses_are_not_cached(api: TestClient) -> None:
    sign_up(api)

    setup = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB)

    assert setup.headers["cache-control"] == "no-store"


def test_enable_only_switches_on_the_secret_that_was_checked(engine: Engine) -> None:
    now = datetime(2026, 11, 22, 12, tzinfo=UTC)
    with Session(engine) as session:
        user_id = session.scalar(
            text(
                "INSERT INTO users (id, email, password_hash) "
                "VALUES (gen_random_uuid(), 'cora@example.com', 'x') RETURNING id"
            )
        )
        repo = TwoFactorRepository(session)
        repo.save_pending(user_id, b"segredo-novo")

        stale = repo.enable(user_id, now, 1, secret=b"segredo-antigo")
        current = repo.enable(user_id, now, 1, secret=b"segredo-novo")
        again = repo.enable(user_id, now, 2, secret=b"segredo-novo")
        session.rollback()

    assert (stale, current, again) == (False, True, False)


def test_me_tells_if_the_second_step_is_on(api: TestClient) -> None:
    sign_up(api)
    assert api.get("/auth/me").json()["two_factor"] is False

    pending = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB)
    assert pending.status_code == 200
    assert api.get("/auth/me").json()["two_factor"] is False  # pedido, mas ainda não ligado

    turn_on(api)
    assert api.get("/auth/me").json()["two_factor"] is True


# --- Segunda etapa obrigatória (fora do uso local) ---

REQUIRED = "two_factor_setup_required"


@pytest.fixture
def strict(api: TestClient) -> TestClient:
    settings = api.app.state.settings  # type: ignore[attr-defined]
    api.app.state.settings = settings.model_copy(  # type: ignore[attr-defined]
        update={"require_two_factor": True}
    )
    return api


def test_nothing_opens_before_the_second_step(strict: TestClient) -> None:
    sign_up(strict)

    assert strict.get("/auth/me").json()[REQUIRED] is True
    for path in ("/portfolio", "/income", "/finance/accounts", "/account/sessions"):
        response = strict.get(path, headers=WEB)
        assert (response.status_code, response.json().get("code")) == (403, REQUIRED), path


def test_every_signed_in_route_is_closed_by_default(strict: TestClient) -> None:
    """Rota nova que use a sessão já nasce fechada: percorre todas as do app."""
    open_ones = {"/auth/me", "/account/2fa", "/health"}
    anonymous = {
        path
        for path, item in strict.app.openapi()["paths"].items()  # type: ignore[attr-defined]
        if "get" in item and "{" not in path
        if strict.get(path, headers=WEB).status_code != 401
    }
    sign_up(strict)

    reached = [
        path
        for path, item in strict.app.openapi()["paths"].items()  # type: ignore[attr-defined]
        if "get" in item and "{" not in path and path not in anonymous | open_ones
        if strict.get(path, headers=WEB).status_code != 403
    ]

    assert reached == []


def test_turning_it_on_opens_the_account(strict: TestClient) -> None:
    sign_up(strict)
    turn_on(strict)

    assert strict.get("/auth/me").json()[REQUIRED] is False
    assert strict.get("/portfolio", headers=WEB).status_code == 200


def test_local_use_stays_optional(api: TestClient) -> None:
    sign_up(api)

    assert api.get("/auth/me").json()[REQUIRED] is False
    assert api.get("/portfolio", headers=WEB).status_code == 200


def test_the_admin_can_rescue_who_lost_the_phone(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    assert password_step(api)["two_factor_required"] is True

    disable_two_factor(session_factory, EMAIL.upper())

    assert api.get("/auth/me").status_code == 401  # as sessões abertas caíram
    assert password_step(api)["two_factor_required"] is False
    actions = [event["action"] for event in api.get("/account/activity", headers=WEB).json()]
    assert "2fa.disabled_by_admin" in actions
    with pytest.raises(AdminError, match="não tem"):
        disable_two_factor(session_factory, EMAIL)
    with pytest.raises(ValueError, match="Nenhuma conta"):
        disable_two_factor(session_factory, "outra@example.com")


def test_repeated_wrong_passwords_show_up_in_the_activity(api: TestClient) -> None:
    sign_up(api)
    body = {"email": EMAIL, "password": "senha errada bem longa"}

    answers = [api.post("/auth/login", json=body, headers=WEB).status_code for _ in range(8)]

    assert answers == [401] * 5 + [429] * 3
    actions = [event["action"] for event in api.get("/account/activity", headers=WEB).json()]
    assert actions.count("login.blocked") == 1  # um aviso, não um por tentativa


def test_blocked_unknown_email_answers_the_same(api: TestClient) -> None:
    body = {"email": "ninguem@example.com", "password": "senha errada bem longa"}

    answers = [api.post("/auth/login", json=body, headers=WEB) for _ in range(6)]

    assert answers[-1].status_code == 429
    assert "Muitas" in answers[-1].json()["detail"]
