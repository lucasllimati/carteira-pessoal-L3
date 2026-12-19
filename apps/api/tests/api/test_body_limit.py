"""O limite de tamanho barra o corpo antes do parse do multipart."""

import asyncio

from carteira.api.middleware import BodySizeLimitMiddleware


def run(content_length: int | None, chunks: list[bytes]) -> tuple[bool, list[dict[str, object]]]:
    called = False
    sent: list[dict[str, object]] = []

    async def inner(scope: object, receive: object, send: object) -> None:
        nonlocal called
        called = True
        while True:
            message = await receive()  # type: ignore[operator]
            if not message.get("more_body"):
                break

    headers = [] if content_length is None else [(b"content-length", str(content_length).encode())]
    scope = {"type": "http", "method": "POST", "path": "/portfolio/preview", "headers": headers}
    queue = [
        {"type": "http.request", "body": c, "more_body": i < len(chunks) - 1}
        for i, c in enumerate(chunks)
    ]

    async def receive() -> dict[str, object]:
        return queue.pop(0)

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    asyncio.run(BodySizeLimitMiddleware(inner, max_bytes=10)(scope, receive, send))  # type: ignore[arg-type]
    return called, sent


def test_declared_length_above_limit_is_rejected_without_calling_the_app() -> None:
    called, sent = run(11, [b"x" * 11])

    assert not called
    assert sent[0]["status"] == 413


def test_streamed_body_above_limit_is_rejected() -> None:
    _, sent = run(None, [b"x" * 6, b"x" * 6])

    assert sent[0]["status"] == 413


def test_body_within_limit_passes() -> None:
    called, sent = run(10, [b"x" * 10])

    assert called
    assert sent == []


def test_non_http_scopes_pass_through() -> None:
    seen: list[str] = []

    async def inner(scope: dict[str, object], receive: object, send: object) -> None:
        seen.append(str(scope["type"]))

    asyncio.run(BodySizeLimitMiddleware(inner, max_bytes=1)({"type": "lifespan"}, None, None))  # type: ignore[arg-type]

    assert seen == ["lifespan"]


def test_disconnect_messages_are_forwarded() -> None:
    received: list[str] = []

    async def inner(scope: object, receive: object, send: object) -> None:
        received.append((await receive())["type"])  # type: ignore[operator]

    async def receive() -> dict[str, object]:
        return {"type": "http.disconnect"}

    scope = {"type": "http", "method": "POST", "path": "/", "headers": []}
    asyncio.run(BodySizeLimitMiddleware(inner, max_bytes=1)(scope, receive, None))  # type: ignore[arg-type]

    assert received == ["http.disconnect"]


SIGNED_IN = [(b"cookie", b"carteira_session=abc"), (b"x-carteira-client", b"web")]


def _signed_in(headers: dict[bytes, bytes]) -> bool:
    return b"carteira_session=" in headers.get(b"cookie", b"") and (
        headers.get(b"x-carteira-client") == b"web"
    )


def _sent(path: str, headers: list[tuple[bytes, bytes]]) -> list[dict[str, object]]:
    sent: list[dict[str, object]] = []

    async def inner(scope: object, receive: object, send: object) -> None:
        await receive()  # type: ignore[operator]

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"x" * 20, "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    scope = {"type": "http", "method": "POST", "path": path, "headers": headers}
    app = BodySizeLimitMiddleware(inner, max_bytes=10, larger={"/notes": 30}, may_grow=_signed_in)
    asyncio.run(app(scope, receive, send))  # type: ignore[arg-type]
    return sent


def test_the_larger_limit_needs_a_session_cookie_and_the_web_header() -> None:
    """Sem login, o caminho das notas fica no teto comum (revisão de segurança de 2026-12-19)."""
    assert _sent("/notes", SIGNED_IN) == []
    assert _sent("/notes", [])[0]["status"] == 413
    assert _sent("/notes", SIGNED_IN[:1])[0]["status"] == 413
    assert _sent("/notes", SIGNED_IN[1:])[0]["status"] == 413


def test_a_path_with_a_larger_limit_accepts_more_and_the_others_do_not() -> None:
    def status(path: str) -> list[dict[str, object]]:
        sent: list[dict[str, object]] = []

        async def inner(scope: object, receive: object, send: object) -> None:
            await receive()  # type: ignore[operator]

        async def receive() -> dict[str, object]:
            return {"type": "http.request", "body": b"x" * 20, "more_body": False}

        async def send(message: dict[str, object]) -> None:
            sent.append(message)

        scope = {"type": "http", "method": "POST", "path": path, "headers": []}
        app = BodySizeLimitMiddleware(inner, max_bytes=10, larger={"/notes": 30})
        asyncio.run(app(scope, receive, send))  # type: ignore[arg-type]
        return sent

    assert status("/notes") == []
    assert status("/notes-other")[0]["status"] == 413
