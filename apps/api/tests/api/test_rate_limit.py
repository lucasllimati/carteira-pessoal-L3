"""Limite de alterações por sessão: geral e de importações (em memória)."""

import pytest
from fastapi.testclient import TestClient

from carteira.api.main import create_app
from carteira.api.rate_limit import MutationLimiter
from conftest import make_settings

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
IP = "10.0.0.1"


def test_limiter_counts_per_session_and_per_bucket() -> None:
    limiter = MutationLimiter(max_mutations=3, max_imports=1, window_seconds=60)

    assert limiter.allow("a", IP, is_import=True) is True
    assert limiter.allow("a", IP, is_import=True) is False  # 1 importação por minuto
    assert limiter.allow("a", IP, is_import=False) is True
    assert limiter.allow("a", IP, is_import=False) is True
    assert limiter.allow("a", IP, is_import=False) is False  # 3 alterações no total
    assert limiter.allow("b", IP, is_import=False) is True  # outra sessão, outra conta


def test_the_window_frees_old_hits() -> None:
    limiter = MutationLimiter(max_mutations=1, max_imports=1, window_seconds=0)

    assert limiter.allow("a", IP, is_import=False) is True
    assert limiter.allow("a", IP, is_import=False) is True


def test_made_up_cookies_do_not_escape_the_ip_ceiling() -> None:
    limiter = MutationLimiter(max_mutations_per_ip=3, max_imports_per_ip=1)

    allowed = [limiter.allow(f"cookie-{n}", IP, is_import=False) for n in range(5)]

    assert allowed == [True, True, True, False, False]
    assert limiter.allow(None, "10.0.0.2", is_import=False) is True  # outro IP


def test_a_refused_request_counts_nowhere() -> None:
    limiter = MutationLimiter(max_mutations=10, max_imports=1, max_imports_per_ip=5)

    assert limiter.allow("a", IP, is_import=True) is True
    assert limiter.allow("a", IP, is_import=True) is False  # a sessão estourou
    # A recusada não gastou a cota de importação do IP: outra sessão ainda importa.
    assert [limiter.allow(s, IP, is_import=True) for s in "bcde"] == [True] * 4


def test_a_full_table_never_drops_an_active_counter() -> None:
    limiter = MutationLimiter(max_mutations=2, max_tracked_keys=4)

    assert limiter.allow("real", IP, is_import=False) is True
    assert limiter.allow("real", IP, is_import=False) is True
    # Enxurrada de cookies de outros IPs: a tabela enche e as novas são recusadas...
    flood = [limiter.allow(f"x{n}", f"10.9.0.{n}", is_import=False) for n in range(10)]
    assert flood.count(True) == 1
    # ...mas a sessão real continua no limite (o contador dela não saiu da tabela).
    assert limiter.allow("real", IP, is_import=False) is False
    assert limiter.tracked_keys() <= 4


def test_empty_windows_make_room_for_new_keys() -> None:
    limiter = MutationLimiter(window_seconds=0, max_tracked_keys=2)

    assert all(limiter.allow(f"s{n}", f"10.0.1.{n}", is_import=False) for n in range(5))
    assert limiter.tracked_keys() <= 2


def test_session_keys_never_carry_the_cookie_itself() -> None:
    limiter = MutationLimiter()

    limiter.allow("token-secreto", IP, is_import=False)

    assert not any("token-secreto" in key for key in limiter._hits)


@pytest.mark.integration
def test_too_many_changes_get_429_and_reads_still_work(api: TestClient) -> None:
    response = api.post(
        "/auth/register", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert response.status_code == 201
    api.app.state.mutation_limiter = MutationLimiter(max_mutations=2, max_imports=1)  # type: ignore[attr-defined]
    body = {"currency": "BRL", "ceiling_price": None, "note": None}

    first = api.put("/watchlist/WEGE3", json=body, headers=WEB)
    second = api.put("/watchlist/ITSA4", json=body, headers=WEB)
    third = api.put("/watchlist/BBAS3", json=body, headers=WEB)

    assert (first.status_code, second.status_code, third.status_code) == (200, 200, 429)
    assert "Aguarde" in third.json()["detail"]
    assert api.get("/watchlist", headers=WEB).status_code == 200


def _client(*, trust: bool, peer: str, per_ip: int = 2) -> TestClient:
    """App sem banco: o limitador roda antes das rotas, então um POST em rota que não
    existe (404) já mostra se o pedido foi contado ou recusado (429)."""
    settings = make_settings()
    settings.trust_cloudflare_ip = trust
    app = create_app(settings)
    app.state.mutation_limiter = MutationLimiter(max_mutations_per_ip=per_ip)
    return TestClient(app, client=(peer, 50000))


def _post_as(client: TestClient, cf_ip: str) -> int:
    headers = {**WEB, "CF-Connecting-IP": cf_ip}
    return client.post("/nao-existe", json={}, headers=headers).status_code


def test_behind_the_tunnel_each_visitor_has_their_own_change_bucket() -> None:
    client = _client(trust=True, peer="127.0.0.1")

    first = [_post_as(client, "203.0.113.10") for _ in range(3)]
    other = _post_as(client, "203.0.113.20")

    # O visitante A estoura o balde dele (2 por minuto); o B, que chega pelo mesmo túnel, não.
    assert first == [404, 404, 429]
    assert other == 404


def test_without_the_setting_the_tunnel_peer_is_one_shared_bucket() -> None:
    client = _client(trust=False, peer="127.0.0.1")

    codes = [_post_as(client, ip) for ip in ("203.0.113.10", "203.0.113.20", "203.0.113.30")]

    assert codes == [404, 404, 429]


def test_a_forged_cloudflare_header_from_a_non_loopback_peer_is_ignored() -> None:
    client = _client(trust=True, peer="10.1.1.1")

    codes = [_post_as(client, f"203.0.113.{n}") for n in range(1, 4)]

    # Quem não vem do túnel local não escolhe o próprio balde trocando o cabeçalho.
    assert codes == [404, 404, 429]
