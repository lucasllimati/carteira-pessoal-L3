"""Leitura das contas e dos lançamentos na Pluggy (Open Finance, ADR 0046).

- Só com as chaves da própria pessoa, que ela põe em Finanças; sem elas nada sai do computador.
- Só leitura: `POST /auth` (troca as chaves por um acesso de 2 horas), `GET /items/{id}`,
  `GET /accounts`, `GET /v2/transactions` e, se a pessoa pedir, `GET /investments`.
  Nenhuma chamada muda nada na Pluggy nem no banco.
- Host fixo, sem cookies, proxy nem redirecionamento, resposta com tamanho máximo e um prazo
  total por pedido. As chaves vão no corpo ou no cabeçalho, nunca na URL nem em log.
- Os ids que entram na URL são sempre UUID, e o endereço da página seguinte só vale se for da
  mesma conta.
- Dinheiro é lido como `Decimal`, direto do texto da resposta.
"""

import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol
from urllib.parse import parse_qs, urlencode
from uuid import UUID

import httpx

from carteira.adapters.market_data.b3_http import CALL_TIMEOUT_SECONDS, HEADERS, no_cookie_client

BASE_URL = "https://api.pluggy.ai"
MAX_BYTES = 12_000_000  # uma página tem até 500 lançamentos
MAX_PAGES = 20
# Abaixo do limite de transação parada do banco de dados (60 s, `persistence/db.py`).
DEADLINE_SECONDS = 45.0
_NEXT = re.compile(r"\?[A-Za-z0-9=&%_.\-+:~/]{1,2000}")

type Json = dict[str, object]


class BankProblem(StrEnum):
    KEYS = "keys"  # chaves recusadas ou vencidas
    NOT_FOUND = "not_found"  # a conexão não existe ou não é destas chaves
    UNAVAILABLE = "unavailable"  # sem resposta, resposta estranha ou limite de pedidos


class BankSourceError(Exception):
    """A Pluggy não entregou o que foi pedido. Sem corpo da resposta nem chaves na mensagem."""

    def __init__(self, problem: BankProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


@dataclass(frozen=True, slots=True)
class BankKeys:
    client_id: str
    client_secret: str

    def __repr__(self) -> str:
        return "BankKeys(***)"


class BankSession(Protocol):
    """Um acesso aberto com as chaves da pessoa."""

    def item(self, item_id: UUID) -> Json: ...

    def accounts(self, item_id: UUID) -> list[Json]: ...

    def transactions(self, account_id: UUID, since: date) -> list[Json]: ...

    def investments(self, item_id: UUID) -> list[Json]: ...


class BankSource(Protocol):
    def open(self, keys: BankKeys) -> BankSession: ...


class PluggySource:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock

    def open(self, keys: BankKeys) -> "PluggySession":
        """Troca as chaves pelo acesso. O prazo total conta daqui."""
        deadline = self._clock() + DEADLINE_SECONDS
        body = _request(
            self._client,
            "POST",
            "/auth",
            remaining=deadline - self._clock(),
            payload={"clientId": keys.client_id, "clientSecret": keys.client_secret},
            on_missing=BankProblem.KEYS,
        )
        token = body.get("apiKey")
        if not isinstance(token, str) or not token.isascii() or not token.isprintable():
            raise BankSourceError(BankProblem.UNAVAILABLE)
        return PluggySession(self._client, token, deadline, self._clock)


class PluggySession:
    def __init__(
        self, client: httpx.Client, token: str, deadline: float, clock: Callable[[], float]
    ) -> None:
        self._client = client
        self._token = token
        self._deadline = deadline
        self._clock = clock

    def _get(self, path: str) -> Json:
        return _request(
            self._client,
            "GET",
            path,
            remaining=self._deadline - self._clock(),
            headers={"X-API-KEY": self._token},
        )

    def item(self, item_id: UUID) -> Json:
        return self._get(f"/items/{item_id}")

    def accounts(self, item_id: UUID) -> list[Json]:
        return _rows(self._get(f"/accounts?{urlencode({'itemId': str(item_id)})}"))

    def transactions(self, account_id: UUID, since: date) -> list[Json]:
        query = urlencode({"accountId": str(account_id), "dateFrom": since.isoformat()})
        path, found = f"/v2/transactions?{query}", list[Json]()
        for _ in range(MAX_PAGES):
            body = self._get(path)
            found.extend(_rows(body))
            following = body.get("next")
            if following is None:
                return found
            path = f"/v2/transactions{_same_account(following, account_id)}"
        # Parar no meio esconderia lançamentos: melhor dizer que não deu.
        raise BankSourceError(BankProblem.UNAVAILABLE)

    def investments(self, item_id: UUID) -> list[Json]:
        found = list[Json]()
        for page in range(1, MAX_PAGES + 1):
            query = urlencode({"itemId": str(item_id), "page": page, "pageSize": 500})
            body = self._get(f"/investments?{query}")
            found.extend(_rows(body))
            pages = body.get("totalPages")
            if not isinstance(pages, int) or page >= pages:
                return found
        raise BankSourceError(BankProblem.UNAVAILABLE)


def _same_account(following: object, account_id: UUID) -> str:
    if (
        not isinstance(following, str)
        or not _NEXT.fullmatch(following)
        or parse_qs(following[1:]).get("accountId") != [str(account_id)]
    ):
        raise BankSourceError(BankProblem.UNAVAILABLE)
    return following


def _rows(body: Json) -> list[Json]:
    rows = body.get("results")
    if not isinstance(rows, list):
        raise BankSourceError(BankProblem.UNAVAILABLE)
    return [row for row in rows if isinstance(row, dict)]


def _request(
    client: httpx.Client,
    method: str,
    path: str,
    *,
    remaining: float,
    headers: Mapping[str, str] | None = None,
    payload: Mapping[str, str] | None = None,
    on_missing: BankProblem = BankProblem.NOT_FOUND,
) -> Json:
    if remaining <= 0:
        raise BankSourceError(BankProblem.UNAVAILABLE)
    limit = time.monotonic() + remaining
    timeout = httpx.Timeout(min(CALL_TIMEOUT_SECONDS, remaining), pool=2.0)
    try:
        with client.stream(
            method,
            BASE_URL + path,
            headers={**HEADERS, **(headers or {})},
            json=dict(payload) if payload is not None else None,
            timeout=timeout,
        ) as response:
            _check_status(response.status_code, on_missing)
            if response.headers.get("content-encoding", "identity") != "identity":
                raise BankSourceError(BankProblem.UNAVAILABLE)
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES or time.monotonic() > limit:
                    raise BankSourceError(BankProblem.UNAVAILABLE)
    except httpx.HTTPError:
        raise BankSourceError(BankProblem.UNAVAILABLE) from None
    try:
        data = json.loads(bytes(body), parse_float=Decimal)
    except (ValueError, RecursionError):
        raise BankSourceError(BankProblem.UNAVAILABLE) from None
    if not isinstance(data, dict):
        raise BankSourceError(BankProblem.UNAVAILABLE)
    return data


def _check_status(code: int, on_missing: BankProblem) -> None:
    if code == httpx.codes.OK:
        return
    if code in {httpx.codes.UNAUTHORIZED, httpx.codes.FORBIDDEN}:
        raise BankSourceError(BankProblem.KEYS)
    if code in {httpx.codes.NOT_FOUND, httpx.codes.BAD_REQUEST}:
        raise BankSourceError(on_missing)
    raise BankSourceError(BankProblem.UNAVAILABLE)
