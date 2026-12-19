"""Middlewares ASGI da API."""

from collections.abc import Callable, Mapping

from starlette.types import ASGIApp, Message, Receive, Scope, Send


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
