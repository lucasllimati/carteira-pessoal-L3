"""Toda rota que altera dados exige o header anti-CSRF (`require_web_client`).

O teste lê o OpenAPI do app montado, sem banco: `require_web_client` declara o header
`x-carteira-client`, então ele aparece em todo POST, PUT, PATCH e DELETE protegido. Uma rota
nova sem a dependência quebra aqui, em vez de depender de alguém lembrar de pô-la. Só
`EXEMPT` fica de fora, cada uma com o motivo.
"""

import base64
from pathlib import Path

from fastapi import Depends, FastAPI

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


def real_app() -> FastAPI:
    settings = Settings(
        _env_file=None,
        app_env=AppEnv.LOCAL,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="db-password",
    )
    return create_app(settings)


def test_every_route_that_changes_data_requires_the_web_client_header() -> None:
    missing = sorted(
        f"{method} {path}"
        for (method, path), protected in mutating_operations(real_app()).items()
        if not protected and (method, path) not in EXEMPT
    )

    assert missing == []


def test_the_walk_actually_sees_the_mutating_routes() -> None:
    """Guarda contra um teste vazio: o app tem mais de cem rotas que alteram dados."""
    operations = mutating_operations(real_app())

    assert len(operations) > 100
    assert ("POST", "/auth/login") in operations


def test_no_route_hides_from_the_openapi_schema() -> None:
    """Rota fora do OpenAPI escaparia da checagem acima."""
    offenders = sorted(
        str(path.relative_to(SRC))
        for path in SRC.rglob("*.py")
        if "include_in_schema" in path.read_text(encoding="utf-8")
    )

    assert offenders == []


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
