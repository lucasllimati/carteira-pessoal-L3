"""Entrega do aviso ao servidor de push do navegador (Google, Apple, Mozilla, Microsoft).

Só sai o endereço do aparelho e a assinatura do servidor, sem corpo (`core/web_push.py`).
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from enum import StrEnum

import httpx

from carteira.adapters.watched_http import WatchedTransport
from carteira.core.web_push import authorization, valid_endpoint

logger = logging.getLogger(__name__)
_TTL_SECONDS = 24 * 60 * 60  # celular desligado: o servidor guarda o aviso por um dia


class Delivery(StrEnum):
    SENT = "sent"
    GONE = "gone"  # o aparelho desligou os avisos: apagar
    FAILED = "failed"


class WebPushSender:
    def __init__(
        self,
        hash_key: str,
        client: httpx.Client | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._key = hash_key
        self._clock = clock
        # Sem redirecionamento: ele levaria o pedido para fora da lista de servidores.
        self._client = client or httpx.Client(
            timeout=5.0, follow_redirects=False, transport=WatchedTransport(trust_env=True)
        )

    def send(self, endpoint: str) -> Delivery:
        if not valid_endpoint(endpoint):
            return Delivery.GONE
        try:
            with self._client.stream(
                "POST",
                endpoint,
                headers={
                    "Authorization": authorization(self._key, endpoint, self._clock()),
                    "TTL": str(_TTL_SECONDS),
                    "Urgency": "normal",
                    "Content-Length": "0",
                },
            ) as response:
                status = response.status_code
        except httpx.HTTPError as exc:
            # Sem o endereço no log: quem o tem pode tentar mandar avisos ao aparelho.
            logger.warning("push failed error=%s", type(exc).__name__)
            return Delivery.FAILED
        if status in {httpx.codes.NOT_FOUND, httpx.codes.GONE}:
            return Delivery.GONE
        if httpx.codes.is_success(status):
            return Delivery.SENT
        logger.warning("push refused status=%d", status)
        return Delivery.FAILED
