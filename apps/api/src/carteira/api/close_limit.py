"""Limite da busca de fechamento (`GET /market/close`), em memória, um processo.

Cada busca pode puxar do provedor a série inteira de um ativo e segura uma conexão do
banco enquanto espera. Sem limite, uma sessão em laço esgotaria o pool e levaria o IP
do servidor a ser bloqueado pelo provedor (as cotações de todos parariam). Então, por
pessoa: uma busca de cada vez e até `MAX_PER_MINUTE` por minuto (429 na hora).
"""

import time
import uuid
from collections import deque
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Lock

MAX_PER_MINUTE = 20
WINDOW_SECONDS = 60.0


class CloseLookupBusyError(Exception):
    """Busca recusada: já há uma desta pessoa ou ela passou do limite do minuto."""


class CloseLookupLimiter:
    def __init__(self, per_minute: int = MAX_PER_MINUTE) -> None:
        self._per_minute = per_minute
        self._recent: dict[uuid.UUID, deque[float]] = {}
        self._running: set[uuid.UUID] = set()
        self._lock = Lock()

    @contextmanager
    def slot(self, user_id: uuid.UUID) -> Iterator[None]:
        now = time.monotonic()
        with self._lock:
            recent = self._recent.setdefault(user_id, deque())
            while recent and now - recent[0] > WINDOW_SECONDS:
                recent.popleft()
            if user_id in self._running or len(recent) >= self._per_minute:
                raise CloseLookupBusyError
            recent.append(now)
            self._running.add(user_id)
        try:
            yield
        finally:
            with self._lock:
                self._running.discard(user_id)


_LIMITER = CloseLookupLimiter()


def get_close_limiter() -> CloseLookupLimiter:
    """Um por processo (substituível nos testes)."""
    return _LIMITER


# Histórico público do ativo (`GET /market/asset-history`): a mesma regra, contada à parte,
# para abrir a página de um ativo não gastar as sugestões de preço do lançamento.
_HISTORY_LIMITER = CloseLookupLimiter()


def get_history_limiter() -> CloseLookupLimiter:
    """Um por processo (substituível nos testes)."""
    return _HISTORY_LIMITER


# Histórico do fundo (`GET /market/fund-history`): a página de um FII abre este e o de cima ao
# mesmo tempo, e no mesmo contador um recusaria o outro.
_FUND_HISTORY_LIMITER = CloseLookupLimiter()


def get_fund_history_limiter() -> CloseLookupLimiter:
    """Um por processo (substituível nos testes)."""
    return _FUND_HISTORY_LIMITER
