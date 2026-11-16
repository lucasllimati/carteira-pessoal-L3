"""Limite de tentativas de login/cadastro (em memória, um processo).

- Chave (e-mail, IP): MAX_FAILURES tentativas em WINDOW_SECONDS. Bloquear por e-mail
  sozinho deixaria qualquer pessoa trancar o login de um familiar; por (e-mail, IP),
  o dono continua entrando de outro lugar.
- Chave IP: MAX_FAILURES_PER_IP tentativas na janela, contra "spraying" (uma senha
  testada em vários e-mails).
- A tentativa é contada **antes** de verificar a senha, de forma atômica, então
  requisições paralelas não furam o limite. Login certo zera só a chave (e-mail, IP).
- No máximo MAX_TRACKED_KEYS chaves (as mais antigas saem primeiro): memória limitada.
- Atrás do Cloudflare Tunnel todo acesso chega de 127.0.0.1; ao expor, usar o IP real
  do header confiável do túnel (ver threat model).
"""

import time
from collections import OrderedDict
from collections.abc import Sequence
from threading import Lock

MAX_FAILURES = 5
MAX_FAILURES_PER_IP = 20
WINDOW_SECONDS = 15 * 60
MAX_TRACKED_KEYS = 10_000


class LoginThrottle:
    def __init__(self) -> None:
        self._hits: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = Lock()

    def attempt(self, keys: Sequence[str], limit: int) -> bool:
        """Registra uma tentativa em cada chave se todas estiverem abaixo do limite."""
        now = time.monotonic()
        with self._lock:
            recent = {key: self._recent(key, now) for key in keys}
            if any(len(hits) >= limit for hits in recent.values()):
                return False
            for key, hits in recent.items():
                hits.append(now)
                self._hits[key] = hits
                self._hits.move_to_end(key)
            while len(self._hits) > MAX_TRACKED_KEYS:
                self._hits.popitem(last=False)
            return True

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def tracked_keys(self) -> int:
        with self._lock:
            return len(self._hits)

    def _recent(self, key: str, now: float) -> list[float]:
        return [t for t in self._hits.get(key, []) if now - t < WINDOW_SECONDS]
