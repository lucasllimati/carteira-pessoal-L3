"""Isolamento entre pessoas que faltava na revisão de 2026-12-07: eventos corporativos
(desdobro, grupamento, bonificação), verificação em duas etapas e o limite por pessoa da
busca de fechamento em `/market/close`. Recurso de outra pessoa = 404 (ou lista vazia)."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi.testclient import TestClient

from carteira.api.close_limit import CloseLookupLimiter, get_close_limiter
from carteira.api.deps import today
from carteira.api.routes.portfolio import get_history_provider
from carteira.core.totp import TIME_STEP_SECONDS, secret_bytes
from carteira.domain.money import Currency
from conftest import freeze_route_clock

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
ANA = "ana@example.com"
BIA = "bia@example.com"
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos;moeda",
        "12/01/2026;ITSA4;compra;100;10,00;0;BRL",
    ]
).encode()
EVENTS = [
    {"event_date": "2026-02-02", "ticker": "ITSA4", "kind": "split", "quantity": "100"},
    {"event_date": "2026-03-02", "ticker": "ITSA4", "kind": "reverse_split", "quantity": "10"},
    {"event_date": "2026-04-01", "ticker": "ITSA4", "kind": "bonus", "quantity": "5"},
    {
        "event_date": "2026-05-04",
        "ticker": "ITSA4",
        "kind": "amortization",
        "quantity": "10",
        "unit_cost": "1.50",
    },
]

_CLOCK: list[datetime] = [datetime.now(UTC)]


@pytest.fixture
def frozen_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    """O código do TOTP e o servidor no mesmo instante, longe da virada do passo."""
    _CLOCK[0] = freeze_route_clock(monkeypatch)


def code(secret: str, offset_steps: int = 0) -> str:
    totp = TOTP(secret_bytes(secret), 6, SHA1(), TIME_STEP_SECONDS, enforce_key_length=False)  # noqa: S303 - RFC 6238
    return totp.generate(int(_CLOCK[0].timestamp()) + offset_steps * TIME_STEP_SECONDS).decode()


def sign_up(api: TestClient, email: str) -> None:
    api.cookies.clear()
    created = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert created.status_code == 201


def log_in(api: TestClient, email: str) -> dict[str, object]:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    response = api.post("/auth/login", json=body, headers=WEB)
    assert response.status_code == 200
    return response.json()  # type: ignore[no-any-return]


def start_setup(api: TestClient) -> str:
    setup = api.post("/account/2fa/setup", json={"password": PASSWORD}, headers=WEB)
    assert setup.status_code == 200
    return str(setup.json()["secret"])


def turn_on(api: TestClient) -> str:
    secret = start_setup(api)
    # Passo anterior: o código do passo atual fica livre para o teste (não vale 2 vezes).
    enabled = api.post("/account/2fa/enable", json={"code": code(secret, -1)}, headers=WEB)
    assert enabled.status_code == 200
    return secret


# --- Eventos corporativos -------------------------------------------------------------


def ana_with_events(api: TestClient) -> list[str]:
    sign_up(api, ANA)
    imported = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert imported.status_code in {200, 201}, imported.text
    ids = []
    for event in EVENTS:
        created = api.post("/corporate-events", json=event, headers=WEB)
        assert created.status_code == 201, created.text
        ids.append(str(created.json()["id"]))
    return ids


def test_corporate_events_of_another_person_are_not_listed(api: TestClient) -> None:
    ana_with_events(api)
    sign_up(api, BIA)

    listed = api.get("/corporate-events").json()

    assert listed == []


@pytest.mark.parametrize("index", range(len(EVENTS)), ids=[e["kind"] for e in EVENTS])
def test_another_person_cannot_change_the_cost_of_my_event(api: TestClient, index: int) -> None:
    ids = ana_with_events(api)
    sign_up(api, BIA)

    response = api.put(f"/corporate-events/{ids[index]}/cost", json={"unit_cost": "1"}, headers=WEB)

    assert response.status_code == 404


@pytest.mark.parametrize("index", range(len(EVENTS)), ids=[e["kind"] for e in EVENTS])
def test_another_person_cannot_edit_my_event(api: TestClient, index: int) -> None:
    ids = ana_with_events(api)
    sign_up(api, BIA)

    response = api.put(f"/corporate-events/{ids[index]}", json=EVENTS[index], headers=WEB)

    assert response.status_code == 404
    log_in(api, ANA)
    listed = {e["id"]: e for e in api.get("/corporate-events").json()}
    assert listed[ids[index]]["quantity"] == EVENTS[index]["quantity"]


@pytest.mark.parametrize("index", range(len(EVENTS)), ids=[e["kind"] for e in EVENTS])
def test_another_person_cannot_delete_my_event(api: TestClient, index: int) -> None:
    ids = ana_with_events(api)
    sign_up(api, BIA)

    response = api.delete(f"/corporate-events/{ids[index]}", headers=WEB)

    assert response.status_code == 404
    log_in(api, ANA)
    assert sorted(e["id"] for e in api.get("/corporate-events").json()) == sorted(ids)


def test_my_events_do_not_reach_the_portfolio_of_another_person(api: TestClient) -> None:
    ana_with_events(api)
    sign_up(api, BIA)

    portfolio = api.get("/portfolio", headers=WEB).json()

    assert portfolio["positions"] == []


# --- Verificação em duas etapas -------------------------------------------------------


@pytest.mark.usefixtures("frozen_clock")
def test_another_person_cannot_confirm_my_pending_setup(api: TestClient) -> None:
    sign_up(api, ANA)
    ana_secret = start_setup(api)
    sign_up(api, BIA)

    stolen = api.post("/account/2fa/enable", json={"code": code(ana_secret)}, headers=WEB)

    assert stolen.status_code == 409  # a Bia não tem cadastro pendente; o da Ana não serve
    assert api.get("/account/2fa", headers=WEB).json()["enabled"] is False
    log_in(api, ANA)
    assert api.get("/account/2fa", headers=WEB).json()["enabled"] is False


@pytest.mark.usefixtures("frozen_clock")
def test_my_pending_setup_still_works_after_another_person_tried_it(api: TestClient) -> None:
    sign_up(api, ANA)
    ana_secret = start_setup(api)
    sign_up(api, BIA)
    api.post("/account/2fa/enable", json={"code": code(ana_secret)}, headers=WEB)
    log_in(api, ANA)

    enabled = api.post("/account/2fa/enable", json={"code": code(ana_secret)}, headers=WEB)

    assert enabled.status_code == 200


@pytest.mark.usefixtures("frozen_clock")
def test_another_person_cannot_turn_off_my_two_factor(api: TestClient) -> None:
    sign_up(api, ANA)
    ana_secret = turn_on(api)
    sign_up(api, BIA)

    response = api.post(
        "/account/2fa/disable",
        json={"password": PASSWORD, "code": code(ana_secret)},
        headers=WEB,
    )

    assert response.status_code == 409  # a Bia não tem 2FA; nada da Ana muda
    assert log_in(api, ANA) == {"email": None, "two_factor_required": True}


@pytest.mark.usefixtures("frozen_clock")
def test_my_valid_code_does_not_open_another_persons_login_challenge(api: TestClient) -> None:
    sign_up(api, ANA)
    ana_secret = turn_on(api)
    sign_up(api, BIA)
    turn_on(api)
    assert log_in(api, BIA) == {"email": None, "two_factor_required": True}

    response = api.post("/auth/login/2fa", json={"code": code(ana_secret)}, headers=WEB)

    assert response.status_code == 401
    assert api.get("/auth/me").status_code == 401


@pytest.mark.usefixtures("frozen_clock")
def test_my_challenge_only_opens_my_own_session(api: TestClient) -> None:
    sign_up(api, ANA)
    ana_secret = turn_on(api)
    sign_up(api, BIA)
    log_in(api, ANA)
    ana_challenge = api.cookies.get("carteira_2fa") or ""
    log_in(api, BIA)  # a Bia entra (sem 2FA) e alguém troca o desafio pelo da Ana
    api.cookies.set("carteira_2fa", ana_challenge)

    response = api.post("/auth/login/2fa", json={"code": code(ana_secret)}, headers=WEB)

    assert response.status_code == 200
    assert api.get("/auth/me").json()["email"] == ANA


# --- Mercado: busca de fechamento (limite por pessoa) ---------------------------------


class FakeHistory:
    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        return {ticker: {date(2024, 1, 2): Decimal("10.50")} for ticker in requests}


@pytest.fixture
def market(api: TestClient) -> Iterator[None]:
    overrides = api.app.dependency_overrides  # type: ignore[attr-defined]
    overrides[today] = lambda: date(2024, 1, 10)
    overrides[get_history_provider] = FakeHistory
    limiter = CloseLookupLimiter()
    overrides[get_close_limiter] = lambda: limiter
    yield
    for dependency in (today, get_history_provider, get_close_limiter):
        overrides.pop(dependency, None)


def lookup(api: TestClient, ticker: str) -> int:
    params = {"ticker": ticker, "date": "2024-01-02"}
    return api.get("/market/close", params=params, headers=WEB).status_code


@pytest.mark.usefixtures("market")
def test_my_close_lookups_do_not_spend_another_persons_quota(api: TestClient) -> None:
    sign_up(api, ANA)
    ana = [lookup(api, f"AAAA{n}") for n in range(21)]
    assert ana[-1] == 429
    sign_up(api, BIA)

    status = lookup(api, "ITSA4")

    assert status == 200
