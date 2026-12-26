"""A transação termina antes de a resposta sair (`api/deps.py::get_db`).

Se terminasse depois, a tela que salva e relê em seguida poderia ver o dado velho, e uma falha
ao gravar chegaria à pessoa como sucesso.
"""

from collections.abc import Iterator
from contextlib import contextmanager

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from carteira.api import deps


class _Recorder:
    """Anota quando a resposta começa a sair."""

    def __init__(self, app: ASGIApp, events: list[str]) -> None:
        self._app = app
        self._events = events

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def noted(message: Message) -> None:
            if message["type"] == "http.response.start":
                self._events.append(f"resposta {message['status']}")
            await send(message)

        await self._app(scope, receive, noted)


def _client(
    monkeypatch: pytest.MonkeyPatch, events: list[str], *, fails: bool = False
) -> TestClient:
    @contextmanager
    def fake(_factory: object) -> Iterator[object]:
        yield object()
        if fails:
            raise RuntimeError("o banco recusou a gravação")
        events.append("gravou")

    monkeypatch.setattr(deps, "transaction", fake)
    app = FastAPI()
    app.dependency_overrides[deps.get_session_factory] = lambda: None

    @app.put("/coisa")
    def save(db: deps.DbSession) -> dict[str, bool]:
        assert db is not None
        return {"ok": True}

    return TestClient(_Recorder(app, events), raise_server_exceptions=False)


def test_the_response_only_leaves_after_the_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    assert _client(monkeypatch, events).put("/coisa").status_code == 200
    assert events == ["gravou", "resposta 200"]


def test_a_failed_commit_is_never_reported_as_success(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []
    assert _client(monkeypatch, events, fails=True).put("/coisa").status_code == 500
    assert events == ["resposta 500"]
