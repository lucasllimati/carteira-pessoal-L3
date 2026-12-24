"""Toda rota que altera dados exige o header anti-CSRF (`require_web_client`).

O teste lê o OpenAPI do app montado, sem banco: `require_web_client` declara o header
`x-carteira-client`, então ele aparece em todo POST, PUT, PATCH e DELETE protegido. Uma rota
nova sem a dependência quebra aqui, em vez de depender de alguém lembrar de pô-la. Só
`EXEMPT` fica de fora, cada uma com o motivo.
"""

import base64
from pathlib import Path

import pytest
from fastapi import Depends, FastAPI, HTTPException

from carteira.api.deps import require_web_client
from carteira.api.main import create_app
from carteira.core.config import AppEnv, Settings

SRC = Path(__file__).resolve().parents[1] / "src" / "carteira"
MUTATING = {"post", "put", "patch", "delete"}
HEADER = "x-carteira-client"

# Rotas que alteram dados sem o header do cliente web, com o motivo de cada uma.
EXEMPT: dict[tuple[str, str], str] = {}


def mutating_operations(app: FastAPI) -> dict[tuple[str, str], bool]:
    """(método, caminho) de cada rota que altera dados -> tem o header anti-CSRF?"""
    result: dict[tuple[str, str], bool] = {}
    for path, operations in app.openapi()["paths"].items():
        for method, operation in operations.items():
            if method not in MUTATING:
                continue
            headers = {
                p["name"].lower() for p in operation.get("parameters", []) if p["in"] == "header"
            }
            result[(method.upper(), path)] = HEADER in headers
    return result


def real_app(env: AppEnv = AppEnv.LOCAL) -> FastAPI:
    settings = Settings(
        _env_file=None,
        app_env=env,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="db-password",
    )
    return create_app(settings)


@pytest.mark.parametrize("env", [AppEnv.LOCAL, AppEnv.PROD])
def test_every_route_that_changes_data_requires_the_web_client_header(env: AppEnv) -> None:
    """Local e produção montam rotas diferentes (a de depuração do portfólio só no local)."""
    missing = sorted(
        f"{method} {path}"
        for (method, path), protected in mutating_operations(real_app(env)).items()
        if not protected and (method, path) not in EXEMPT
    )

    assert missing == []


def test_the_walk_actually_sees_the_mutating_routes() -> None:
    """Guarda contra um teste vazio: o app tem mais de cem rotas que alteram dados."""
    operations = mutating_operations(real_app())

    assert len(operations) > 100
    assert ("POST", "/auth/login") in operations


def test_no_route_hides_from_the_openapi_schema() -> None:
    """Rota fora do OpenAPI (ou que não é HTTP comum) escaparia da checagem acima."""
    tokens = ("include_in_schema", "add_route(", "add_websocket_route", ".websocket(", ".mount(")
    offenders = sorted(
        f"{path.relative_to(SRC)}: {token}"
        for path in SRC.rglob("*.py")
        for token in tokens
        if token in path.read_text(encoding="utf-8")
    )

    assert offenders == []


def test_only_known_kinds_of_route_are_mounted_and_plain_routes_are_read_only() -> None:
    """Nada de `Mount`, WebSocket ou `Route` que altere dados fora do OpenAPI."""
    kinds = {type(route).__name__ for route in real_app().routes}

    assert kinds <= {"APIRoute", "Route", "_IncludedRouter"}
    for route in real_app().routes:
        if type(route).__name__ == "Route":
            assert set(route.methods or ()) <= {"GET", "HEAD"}  # type: ignore[attr-defined]


def test_exemptions_still_exist_and_still_lack_the_header() -> None:
    """Uma isenção velha (rota removida ou já protegida) é lixo: o teste a denuncia."""
    operations = mutating_operations(real_app())

    stale = sorted(f"{m} {p}" for (m, p) in EXEMPT if operations.get((m, p)) is not False)

    assert stale == []


def test_the_check_catches_a_route_without_the_header() -> None:
    """O próprio verificador precisa reprovar uma rota que esqueceu a dependência."""
    toy = FastAPI()

    @toy.post("/safe", dependencies=[Depends(require_web_client)])
    def safe() -> None: ...

    @toy.delete("/forgot")
    def forgot() -> None: ...

    @toy.get("/read")
    def read() -> None: ...

    assert mutating_operations(toy) == {("POST", "/safe"): True, ("DELETE", "/forgot"): False}


@pytest.mark.parametrize(
    ("client", "fetch_site", "allowed"),
    [
        ("web", None, True),
        ("web", "same-origin", True),
        ("web", "same-site", True),
        ("web", "none", True),
        ("web", "cross-site", False),
        (None, None, False),
        ("", None, False),
        ("mobile", None, False),
        ("WEB", None, False),
    ],
)
def test_require_web_client_itself_refuses_what_it_should(
    client: str | None, fetch_site: str | None, allowed: bool
) -> None:
    """O OpenAPI só prova que o header está declarado; aqui está o que a dependência faz."""
    if allowed:
        assert require_web_client(client, fetch_site) is None
    else:
        with pytest.raises(HTTPException) as caught:
            require_web_client(client, fetch_site)
        assert caught.value.status_code == 403
