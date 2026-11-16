"""Limite de tentativas de login (em memória, por e-mail normalizado).

Depois de MAX_FAILURES falhas dentro de WINDOW_SECONDS, novas tentativas para o mesmo
e-mail são recusadas (429) até a janela passar, mesmo com a senha certa. Basta para o
uso local/familiar; com mais de um processo da API, mover para o banco ou Redis.
"""

import time
from collections import defaultdict
from threading import Lock

MAX_FAILURES = 5
WINDOW_SECONDS = 15 * 60


class LoginThrottle:
    def __init__(self) -> None:
        self._failures: defaultdict[str, list[float]] = defaultdict(list)
        self._lock = Lock()

    def _recent(self, key: str, now: float) -> list[float]:
        recent = [t for t in self._failures[key] if now - t < WINDOW_SECONDS]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def is_blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._recent(key, time.monotonic())) >= MAX_FAILURES

    def record_failure(self, key: str) -> None:
        with self._lock:
            self._failures[key].append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
