"""Limite de alterações por sessão e por IP (em memória, um processo).

Toda requisição que altera dados (POST, PUT, PATCH, DELETE) conta numa janela de 60 s
em **duas** chaves ao mesmo tempo, e só passa se as duas estiverem abaixo do limite:

- a do IP: até `MAX_MUTATIONS_PER_IP` alterações e `MAX_IMPORTS_PER_IP` importações por
  minuto. É o teto real: trocar o cookie a cada requisição não escapa dela;
- a da sessão (hash do cookie, se houver): até `MAX_MUTATIONS` alterações e `MAX_IMPORTS`
  importações por minuto, para uma sessão não gastar sozinha o teto do IP.

Passou do limite: 429 na hora, sem tocar no banco. Login e cadastro têm o limitador
próprio (`throttle.py`), mais rígido, e também passam por aqui.

Memória limitada a `MAX_TRACKED_KEYS` janelas: quando enche, saem só as janelas já
vazias (sem acerto no último minuto); se ainda assim não couber, a requisição nova é
recusada. Uma enxurrada de cookies inventados nunca descarta o contador de quem está
de fato usando o app.
"""

import hashlib
import time
from collections import OrderedDict, deque
from collections.abc import Mapping
from threading import Lock

WINDOW_SECONDS = 60.0
MAX_MUTATIONS = 120
MAX_IMPORTS = 10
MAX_MUTATIONS_PER_IP = 600
MAX_IMPORTS_PER_IP = 30
MAX_TRACKED_KEYS = 10_000
MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class MutationLimiter:
    def __init__(
        self,
        *,
        max_mutations: int = MAX_MUTATIONS,
        max_imports: int = MAX_IMPORTS,
        max_mutations_per_ip: int = MAX_MUTATIONS_PER_IP,
        max_imports_per_ip: int = MAX_IMPORTS_PER_IP,
        window_seconds: float = WINDOW_SECONDS,
        max_tracked_keys: int = MAX_TRACKED_KEYS,
    ) -> None:
        self._session_limits = {"all": max_mutations, "imports": max_imports}
        self._ip_limits = {"all": max_mutations_per_ip, "imports": max_imports_per_ip}
        self._window = window_seconds
        self._max_keys = max_tracked_keys
        self._hits: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def allow(self, session_cookie: str | None, ip: str, *, is_import: bool) -> bool:
        """Conta a requisição em todas as janelas dela, ou em nenhuma (tudo ou nada)."""
        buckets = ["all", "imports"] if is_import else ["all"]
        limits = {f"{b}|ip:{ip}": self._ip_limits[b] for b in buckets}
        if session_cookie:
            digest = hashlib.sha256(session_cookie.encode()).hexdigest()[:32]
            limits |= {f"{b}|s:{digest}": self._session_limits[b] for b in buckets}
        return self._take(limits, time.monotonic())

    def tracked_keys(self) -> int:
        with self._lock:
            return len(self._hits)

    def _take(self, limits: Mapping[str, int], now: float) -> bool:
        with self._lock:
            windows = {key: self._recent(key, now) for key in limits}
            if any(len(windows[key]) >= limit for key, limit in limits.items()):
                return False
            new_keys = [key for key in limits if key not in self._hits]
            if new_keys and not self._make_room(len(new_keys), now):
                return False
            for key, window in windows.items():
                window.append(now)
                self._hits[key] = window
                self._hits.move_to_end(key)
            return True

    def _recent(self, key: str, now: float) -> deque[float]:
        window = self._hits.get(key, deque())
        while window and now - window[0] >= self._window:
            window.popleft()
        return window

    def _make_room(self, needed: int, now: float) -> bool:
        """Abre espaço tirando só janelas vazias, das mais antigas para as mais novas."""
        if len(self._hits) + needed <= self._max_keys:
            return True
        for key in list(self._hits):
            if not self._recent(key, now):
                del self._hits[key]
                if len(self._hits) + needed <= self._max_keys:
                    return True
        return False
