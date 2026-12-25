"""Cookies com o prefixo `__Host-` em produção (sem banco)."""

import asyncio
import base64

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.testclient import TestClient
from starlette.types import Message, Receive, Scope, Send

from carteira.api.main import create_app
from carteira.api.middleware import HostCookieMiddleware
from carteira.core.config import AppEnv, Settings


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(HostCookieMiddleware)

    @app.post("/enter")
    def enter(response: Response) -> None:
        response.set_cookie("carteira_session", "abc", httponly=True, secure=True, path="/")
        response.set_cookie("outro", "1")

    @app.post("/leave")
    def leave(response: Response) -> None:
        response.delete_cookie("carteira_session", path="/")

    @app.get("/seen")
    def seen(request: Request) -> dict[str, str]:
        return request.cookies

    return TestClient(app, base_url="https://testserver")


def test_the_browser_gets_the_prefix_and_the_app_reads_the_short_name(client: TestClient) -> None:
    given = client.post("/enter").headers.get_list("set-cookie")

    assert given[0].startswith("__Host-carteira_session=abc;")
    assert given[0].lower().count("secure") == 1
    assert "domain" not in given[0].lower()
    assert given[1].startswith("outro=1")
    assert client.get("/seen").json() == {"carteira_session": "abc", "outro": "1"}


def test_a_cookie_planted_without_the_prefix_is_ignored(client: TestClient) -> None:
    planted = "carteira_session=plantado; __Host-carteira_session=meu; carteira_2fa=x"

    assert client.get("/seen", headers={"cookie": planted}).json() == {"carteira_session": "meu"}


def test_leaving_really_clears_the_cookie(client: TestClient) -> None:
    client.post("/enter")

    dropped = client.post("/leave").headers["set-cookie"]

    # Sem `Secure`, o navegador recusaria a ordem de apagar um cookie `__Host-`.
    assert dropped.startswith('__Host-carteira_session="";')
    assert "Secure" in dropped
    assert "carteira_session" not in client.get("/seen").json()


@pytest.mark.parametrize(("env", "prefixed"), [(AppEnv.LOCAL, False), (AppEnv.PROD, True)])
def test_only_protected_environments_use_the_prefix(env: AppEnv, prefixed: bool) -> None:
    settings = Settings(
        _env_file=None,
        app_env=env,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="sintetica",
    )

    names = [getattr(item.cls, "__name__", "") for item in create_app(settings).user_middleware]

    assert ("HostCookieMiddleware" in names) is prefixed
    assert not prefixed or names[0] == "HostCookieMiddleware"


def read_by_the_app(cookie: bytes) -> dict[str, str]:
    """Os cookies que a rota lê de um cabeçalho cru (o `TestClient` recodifica em UTF-8)."""
    seen: dict[str, str] = {}

    async def app(scope: Scope, _receive: Receive, _send: Send) -> None:
        seen.update(Request(scope).cookies)

    async def receive() -> Message:
        return {"type": "http.request"}

    async def send(_message: Message) -> None:
        return None

    scope = {"type": "http", "headers": [(b"cookie", cookie)]}
    asyncio.run(HostCookieMiddleware(app)(scope, receive, send))
    return seen


@pytest.mark.parametrize("blank", [b"\xa0", b"\x85", b"\x1c", b" \xa0"])
def test_an_odd_blank_does_not_smuggle_the_short_name(blank: bytes) -> None:
    """O Starlette tira estes brancos do nome: o descarte precisa enxergar o mesmo nome."""
    planted = blank + b"carteira_session=plantado"
    mine = b"__Host-carteira_session=meu"

    assert read_by_the_app(planted + b"; " + mine) == {"carteira_session": "meu"}
    assert read_by_the_app(mine + b"; " + planted) == {"carteira_session": "meu"}
    # O navegador só protege o nome que começa de fato com o prefixo.
    assert read_by_the_app(blank + mine) == {}
