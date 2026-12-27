"""HTTP comum às rotas públicas do site da B3 (proventos e cadastro, ADR 0011 e 0012).

- Host fixo, parâmetros em JSON codificado em base64 no caminho (como o próprio site).
- Sem cookies (o jar com a política que recusa todos vai direto ao cliente: um
  `httpx.Cookies(jar)` copiaria os cookies para um jar sem a política), sem proxy do
  ambiente, sem redirecionamento, User-Agent genérico, sem compressão (resposta
  comprimida é recusada: o limite conta o que chega).
- Cada chamada limitada ao que resta do prazo total; resposta até `MAX_RESPONSE_BYTES`.
- `load_json`: a B3 às vezes devolve o JSON dentro de uma string, ou numa lista de um.
- `TimedCache`: resposta boa e falha guardadas por prazos diferentes; prazo total
  estourado não entra (não é falha da B3).
"""

import base64
import json
import threading
from collections.abc import Callable, Mapping
from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx

from carteira.adapters.watched_http import WatchedTransport

BASE_URL = "https://sistemaswebb3-listados.b3.com.br"
MAX_RESPONSE_BYTES = 2_000_000
CALL_TIMEOUT_SECONDS = 10.0
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible)",
    "Accept": "application/json",
    "Accept-Encoding": "identity",
}


def encoded(params: dict[str, object]) -> str:
    return base64.b64encode(json.dumps(params, separators=(",", ":")).encode()).decode()


def no_cookie_client(client: httpx.Client | None = None) -> httpx.Client:
    """O cliente dado (testes) ou um novo, sempre com o jar que recusa cookies."""
    client = client or httpx.Client(
        timeout=httpx.Timeout(CALL_TIMEOUT_SECONDS, pool=2.0),
        follow_redirects=False,
        trust_env=False,
        transport=WatchedTransport(),
    )
    client.cookies = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
    return client


def acceptable(response: httpx.Response) -> bool:
    """HTTP 200, sem compressão e tamanho declarado dentro do limite."""
    if response.status_code != httpx.codes.OK:
        return False
    if response.headers.get("content-encoding", "identity") != "identity":
        return False
    declared = response.headers.get("content-length", "")
    return not (declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES)


def download(
    client: httpx.Client,
    path: str,
    *,
    deadline: float,
    clock: Callable[[], float],
    base_url: str = BASE_URL,
    headers: Mapping[str, str] = HEADERS,
) -> bytes | None:
    """O corpo da resposta, ou `None` em qualquer problema (nunca lança)."""
    remaining = deadline - clock()
    if remaining <= 0:
        return None
    timeout = httpx.Timeout(min(CALL_TIMEOUT_SECONDS, remaining), pool=2.0)
    try:
        with client.stream("GET", base_url + path, headers=headers, timeout=timeout) as response:
            if not acceptable(response):
                return None
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():  # sem compressão (recusada acima)
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES or clock() > deadline:
                    return None
                chunks.append(chunk)
    except httpx.HTTPError:
        return None
    return b"".join(chunks) or None


def load_json(body: bytes) -> object:
    """JSON da B3: desembrulha uma string com JSON (uma vez) e a lista de um item."""
    data = json.loads(body)
    if isinstance(data, str):
        data = json.loads(data)
    if isinstance(data, list):
        data = data[0] if len(data) == 1 else None
    return data


class TimedCache[K, V]:
    """Guarda o resultado por chave: `ok_seconds` quando há valor, `failed_seconds`
    quando é `None` (falha). Tamanho limitado: cheio, descarta o quarto mais antigo."""

    def __init__(
        self,
        *,
        ok_seconds: float,
        failed_seconds: float,
        clock: Callable[[], float],
        max_items: int = 2000,
    ) -> None:
        self._ok = ok_seconds
        self._failed = failed_seconds
        self._clock = clock
        self._max = max_items
        self._lock = threading.Lock()
        self._items: dict[K, tuple[float, V | None]] = {}

    def get(self, key: K) -> tuple[bool, V | None]:
        with self._lock:
            hit = self._items.get(key)
        if hit is None:
            return False, None
        stored_at, value = hit
        ttl = self._ok if value is not None else self._failed
        return self._clock() - stored_at < ttl, value

    def put(self, key: K, value: V | None) -> None:
        with self._lock:
            if len(self._items) >= self._max:
                oldest = sorted(self._items, key=lambda item: self._items[item][0])
                for item in oldest[: self._max // 4]:
                    del self._items[item]
            self._items[key] = (self._clock(), value)
