"""Transporte do httpx que anota na Administração se cada fonte externa respondeu (ADR 0050).

Só o servidor e o resultado: nem caminho, nem parâmetro, nem corpo, que levam ativos.
"""

from time import monotonic
from typing import override

import httpx

from carteira.core.telemetry import TELEMETRY, Telemetry, elapsed_ms

_REFUSALS = {httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN, httpx.codes.TOO_MANY_REQUESTS}


class WatchedTransport(httpx.BaseTransport):
    def __init__(
        self,
        inner: httpx.BaseTransport | None = None,
        *,
        trust_env: bool = False,
        telemetry: Telemetry = TELEMETRY,
        knocking: bool = False,
    ) -> None:
        self._inner = inner or httpx.HTTPTransport(trust_env=trust_env)
        self._telemetry = telemetry
        # Só batendo à porta: a B3 e a Pluggy recusam a página inicial mesmo no ar.
        self._refusals = {httpx.codes.TOO_MANY_REQUESTS} if knocking else _REFUSALS

    @override
    def handle_request(self, request: httpx.Request) -> httpx.Response:
        since = monotonic()
        try:
            response = self._inner.handle_request(request)
        except httpx.HTTPError as exc:
            self._telemetry.source(request.url.host, elapsed_ms(since), type(exc).__name__)
            raise
        # 404 é resposta: a fonte está de pé e não tem aquele ativo.
        refused = httpx.codes.is_server_error(response.status_code) or (
            response.status_code in self._refusals
        )
        failure = str(response.status_code) if refused else None
        self._telemetry.source(request.url.host, elapsed_ms(since), failure)
        return response

    @override
    def close(self) -> None:
        self._inner.close()
