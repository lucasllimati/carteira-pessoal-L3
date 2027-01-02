"""Índice de medo e ganância em cripto, da API pública da alternative.me (ADR 0064).

- Pedido fixo, igual para todo mundo: nenhum ativo nem dado da pessoa sai. A fonte pede que o
  nome dela apareça ao lado do número.
- As mesmas travas das outras fontes (`b3_http`): host fixo, sem cookies, proxy nem
  redirecionamento, resposta limitada.
- Uma consulta a cada hora; a falha também espera uma hora e não apaga a resposta boa.
"""

import json
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from threading import Lock

import httpx

from carteira.adapters.market_data.b3_http import CALL_TIMEOUT_SECONDS, download, no_cookie_client
from carteira.domain.market_mood import MoodDay

BASE_URL = "https://api.alternative.me"
DAYS = 365
PATH = f"/fng/?limit={DAYS}"
_MAX_VALUE = 100
_HOUR_SECONDS = 3_600.0


def parse(body: bytes) -> tuple[MoodDay, ...]:
    """Um valor por dia, em ordem; qualquer linha estranha é erro."""
    found: dict[object, MoodDay] = {}
    for row in json.loads(body)["data"][:DAYS]:
        value = int(row["value"])
        if not 0 <= value <= _MAX_VALUE:
            raise ValueError("valor")
        day = datetime.fromtimestamp(int(row["timestamp"]), UTC).date()
        found[day] = MoodDay(day, value)
    if not found:
        raise ValueError("vazio")
    return tuple(sorted(found.values(), key=lambda item: item.day))


class AlternativeMeProvider:
    def __init__(
        self, client: httpx.Client | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._lock = Lock()
        self._found: tuple[MoodDay, ...] = ()
        self._next = 0.0

    def days(self) -> tuple[MoodDay, ...]:
        with self._lock:
            now = self._clock()
            if now < self._next:
                return self._found
            self._next = now + _HOUR_SECONDS
            body = download(
                self._client,
                PATH,
                deadline=now + CALL_TIMEOUT_SECONDS,
                clock=self._clock,
                base_url=BASE_URL,
            )
            # Resposta estranha: fica a boa de antes.
            with suppress(ValueError, KeyError, TypeError, AttributeError, OverflowError, OSError):
                self._found = parse(body or b"")
            return self._found
