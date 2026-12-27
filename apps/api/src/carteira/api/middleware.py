"""Middlewares ASGI da API."""

from collections.abc import Callable, Mapping
from time import monotonic

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from carteira.core.telemetry import TELEMETRY, UNKNOWN_ROUTE, Telemetry, elapsed_ms

HOST_PREFIX = b"__Host-"


class HostCookieMiddleware:
    """Em produção, os cookies do app (`carteira_*`) vão ao navegador como `__Host-carteira_*`.

    Com o prefixo, o navegador só aceita o cookie por https, sem `Domain` e em `/`: outro
    endereço do mesmo domínio não consegue plantar uma sessão. O resto da API continua com o
    nome curto; o nome curto que chega de fora é descartado, senão o prefixo não protegeria.
    """

    def __init__(self, app: ASGIApp, own: bytes = b"carteira_") -> None:
        self.app = app
        self.own = own

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def prefixed_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [(k, self._outgoing(k, v)) for k, v in message.get("headers", [])]
                message = {**message, "headers": headers}
            await send(message)

        headers = [(k, self._incoming(k, v)) for k, v in scope.get("headers") or []]
        await self.app({**scope, "headers": headers}, receive, prefixed_send)

    def _incoming(self, name: bytes, value: bytes) -> bytes:
        if name.lower() != b"cookie":
            return value
        pairs = (pair.strip(b" \t") for pair in value.split(b";"))
        return b"; ".join(kept for pair in pairs if (kept := self._one(pair)) is not None)

    def _one(self, pair: bytes) -> bytes | None:
        """O par como a API deve ver; `None` = descartado."""
        if pair.startswith(HOST_PREFIX + self.own):
            return pair.removeprefix(HOST_PREFIX)
        # O Starlette lê em latin-1 e tira qualquer branco Unicode do nome (`\xa0`, `\x85`):
        # comparar os bytes crus deixaria passar um nome que depois vira o nosso.
        name = pair.decode("latin-1").partition("=")[0].strip()
        bare = name.removeprefix(HOST_PREFIX.decode()).strip()
        return None if bare.startswith(self.own.decode()) else pair

    def _outgoing(self, name: bytes, value: bytes) -> bytes:
        if name.lower() != b"set-cookie" or not value.startswith(self.own):
            return value
        # Também ao apagar: sem `Secure`, o navegador ignora a ordem e o cookie fica.
        secure = b"" if b"; secure" in value.lower() else b"; Secure"
        return HOST_PREFIX + value + secure


class BodySizeLimitMiddleware:
    """Recusa com 413 corpos acima do limite **antes** do parse (multipart, JSON).

    Confere o Content-Length declarado e também conta os bytes recebidos, para cobrir
    envio chunked sem Content-Length. Sem isso o Starlette gravaria o upload inteiro
    num arquivo temporário antes de o handler checar o tamanho. `larger` dá um teto maior
    a caminhos exatos que recebem vários arquivos, só quando `may_grow` aceita os
    cabeçalhos (cookie de sessão e cliente web): sem login, o teto comum. O corpo é lido
    antes de a sessão ser conferida, então o teto maior não fica aberto a qualquer um.
    """

    def __init__(
        self,
        app: ASGIApp,
        max_bytes: int,
        larger: Mapping[str, int] | None = None,
        may_grow: Callable[[Mapping[bytes, bytes]], bool] | None = None,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.larger = dict(larger or {})
        self.may_grow = may_grow

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        limit = self.max_bytes
        if scope["path"] in self.larger and (self.may_grow is None or self.may_grow(headers)):
            limit = self.larger[scope["path"]]
        declared = headers.get(b"content-length")
        if declared is not None and declared.isdigit() and int(declared) > limit:
            await _reject(send)
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _BodyTooLargeError
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _BodyTooLargeError:
            await _reject(send)


class _BodyTooLargeError(Exception):
    pass


async def _reject(send: Send) -> None:
    body = b'{"detail":"Arquivo maior que o limite permitido."}'
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})


class TelemetryMiddleware:
    """Conta os pedidos por rota, situação e tempo para a Administração (ADR 0050).

    Lê a rota que o FastAPI escolheu, já com os nomes no lugar dos valores. O que nenhuma
    rota atendeu entra num balde só: o endereço digitado pode trazer qualquer coisa.
    """

    def __init__(self, app: ASGIApp, telemetry: Telemetry = TELEMETRY) -> None:
        self.app = app
        self.telemetry = telemetry

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/health":
            await self.app(scope, receive, send)
            return
        since = monotonic()
        status = 500

        async def watched_send(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        kind: str | None = None
        try:
            await self.app(scope, receive, watched_send)
        except Exception as exc:
            status, kind = 500, type(exc).__name__
            raise
        finally:
            route = getattr(scope.get("route"), "path", None) or UNKNOWN_ROUTE
            kind = kind or scope.get("state", {}).get("failure")
            self.telemetry.request(scope["method"], route, status, elapsed_ms(since), kind)
