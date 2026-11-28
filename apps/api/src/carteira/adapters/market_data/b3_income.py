"""Proventos anunciados pelas rotas JSON públicas do site da B3 (ADR 0011).

- Empresas: `listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/<base64>`;
  fundos imobiliários: `fundsProxy/fundsCall/GetListedSupplementFunds/<base64>`. Os
  parâmetros vão em JSON codificado em base64 no caminho, como o próprio site faz.
- Rotas não documentadas: cada resposta é validada inteira. Qualquer coisa estranha
  (HTTP diferente de 200, não JSON, aninhamento fundo, campo fora do formato, data
  inexistente, valor absurdo, resposta grande) faz o código entrar em `failed`; a
  porta nunca lança.
- Só as linhas do escopo (ação, unit ou cota do próprio código, tipo conhecido, com
  pagamento) são validadas; o resto conta em `ignored` sem derrubar o código. Mais de
  `MAX_ITEMS` linhas numa resposta é falha.
- Sai só o código de 4 letras (`[A-Z]{4}`) de cada empresa ou fundo, no máximo
  `MAX_CODES` por busca, com prazo total (e cada chamada limitada ao que resta dele).
  Sem cookies (política que recusa todos), sem proxy do ambiente, sem redirecionamento,
  sem compressão (o limite de tamanho conta o que chega), User-Agent genérico.
- Cache por código (dado público, igual para todos): resposta boa vale `CACHE_SECONDS`,
  falha (inclusive 429) espera `FAILURE_SECONDS`. Cliques repetidos não voltam à B3.
  Uso pessoal e sem fins comerciais.
"""

import base64
import json
import re
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from http.cookiejar import CookieJar, DefaultCookiePolicy

import httpx

from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import Announcement, AnnouncementFetch, ticker_from_isin

BASE_URL = "https://sistemaswebb3-listados.b3.com.br"
_COMPANY_PATH = "/listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/"
_FUND_PATH = "/fundsProxy/fundsCall/GetListedSupplementFunds/"
_FII_TYPE = 7
MAX_CODES = 100
MAX_RESPONSE_BYTES = 2_000_000
MAX_PARALLEL = 4
TOTAL_DEADLINE_SECONDS = 45.0
MAX_RATE = Decimal(10) ** 6
MAX_ITEMS = 1000
CALL_TIMEOUT_SECONDS = 10.0
CACHE_SECONDS = 3600.0
FAILURE_SECONDS = 600.0
MAX_CACHED = 2000
_CODE = re.compile(r"[A-Z]{4}")
_RATE = re.compile(r"\d{1,7}(,\d{1,12})?")
_DATE = re.compile(r"\d{2}/\d{2}/\d{4}")
_EARLIEST = date(2000, 1, 1)
_LATEST = date(2100, 1, 1)
_KINDS = {
    "DIVIDENDO": IncomeKind.DIVIDEND,
    "JRS CAP PROPRIO": IncomeKind.JCP,
    "RENDIMENTO": IncomeKind.FII_INCOME,
}
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible)",
    "Accept": "application/json",
    "Accept-Encoding": "identity",
}


class _InvalidAnswerError(ValueError):
    """Resposta fora do formato esperado: o código inteiro vira falha."""


def _encoded(params: dict[str, object]) -> str:
    return base64.b64encode(json.dumps(params, separators=(",", ":")).encode()).decode()


def _day(raw: object, *, required: bool) -> date | None:
    if raw in ("", None) and not required:
        return None
    if not isinstance(raw, str) or not _DATE.fullmatch(raw):
        raise _InvalidAnswerError("data")
    try:
        day = datetime.strptime(raw, "%d/%m/%Y").date()  # noqa: DTZ007 - data de negócio, sem hora
    except ValueError:
        raise _InvalidAnswerError("data inexistente") from None
    if not _EARLIEST <= day < _LATEST:
        raise _InvalidAnswerError("data fora da faixa")
    return day


def _rate(raw: object) -> Decimal:
    if not isinstance(raw, str) or not _RATE.fullmatch(raw):
        raise _InvalidAnswerError("valor")
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation:  # pragma: no cover - o formato já foi conferido
        raise _InvalidAnswerError("valor") from None
    if not 0 < value < MAX_RATE:
        raise _InvalidAnswerError("valor fora da faixa")
    return value


type _Found = tuple[list[Announcement], int]


class B3IncomeProvider:
    def __init__(
        self, client: httpx.Client | None = None, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(CALL_TIMEOUT_SECONDS, pool=2.0),
            follow_redirects=False,
            trust_env=False,
        )
        # O jar direto: `httpx.Cookies(jar)` copiaria os cookies para um jar sem a política.
        self._client.cookies = CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL)
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: dict[tuple[str, bool], tuple[float, _Found | None]] = {}

    def announcements(self, *, companies: Iterable[str], funds: Iterable[str]) -> AnnouncementFetch:
        wanted = [(code, False) for code in sorted(set(companies))] + [
            (code, True) for code in sorted(set(funds))
        ]
        wanted = [(code, fund) for code, fund in wanted if _CODE.fullmatch(code)]
        over = [code for code, _ in wanted[MAX_CODES:]]
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        results = list(
            self._executor.map(
                lambda pair: self._one(pair[0], fund=pair[1], deadline=deadline),
                wanted[:MAX_CODES],
            )
        )
        announcements: list[Announcement] = []
        failed: list[str] = list(over)
        ignored = 0
        for (code, _), result in zip(wanted[:MAX_CODES], results, strict=True):
            if result is None:
                failed.append(code)
                continue
            found, skipped = result
            announcements.extend(found)
            ignored += skipped
        return AnnouncementFetch(announcements, sorted(failed), ignored)

    def _cached(self, code: str, *, fund: bool) -> tuple[bool, _Found | None]:
        with self._lock:
            hit = self._cache.get((code, fund))
        if hit is None:
            return False, None
        stored_at, found = hit
        ttl = CACHE_SECONDS if found is not None else FAILURE_SECONDS
        return self._clock() - stored_at < ttl, found

    def _remember(self, code: str, *, fund: bool, found: _Found | None) -> None:
        with self._lock:
            if len(self._cache) >= MAX_CACHED:
                oldest = sorted(self._cache, key=lambda key: self._cache[key][0])
                for key in oldest[: MAX_CACHED // 4]:
                    del self._cache[key]
            self._cache[code, fund] = (self._clock(), found)

    def _one(self, code: str, *, fund: bool, deadline: float) -> _Found | None:
        fresh, found = self._cached(code, fund=fund)
        if fresh:
            return found
        found = self._fetch(code, fund=fund, deadline=deadline)
        if found is None and self._clock() > deadline:
            return None  # prazo total estourado não é falha da B3: não guarda
        self._remember(code, fund=fund, found=found)
        return found

    def _fetch(self, code: str, *, fund: bool, deadline: float) -> _Found | None:
        params: dict[str, object] = (
            {"cnpj": "0", "identifierFund": code, "typeFund": _FII_TYPE}
            if fund
            else {"issuingCompany": code, "language": "pt-br"}
        )
        path = (_FUND_PATH if fund else _COMPANY_PATH) + _encoded(params)
        body = self._download(path, deadline)
        if body is None:
            return None
        try:
            return _parse(body, code)
        except (_InvalidAnswerError, ValueError, RecursionError):
            return None

    def _download(self, path: str, deadline: float) -> bytes | None:
        remaining = deadline - self._clock()
        if remaining <= 0:
            return None
        timeout = httpx.Timeout(min(CALL_TIMEOUT_SECONDS, remaining), pool=2.0)
        try:
            with self._client.stream(
                "GET", BASE_URL + path, headers=_HEADERS, timeout=timeout
            ) as response:
                if not _acceptable(response):
                    return None
                chunks: list[bytes] = []
                size = 0
                for chunk in response.iter_bytes():  # sem compressão (recusada acima)
                    size += len(chunk)
                    if size > MAX_RESPONSE_BYTES or self._clock() > deadline:
                        return None
                    chunks.append(chunk)
        except httpx.HTTPError:
            return None
        return b"".join(chunks) or None


def _acceptable(response: httpx.Response) -> bool:
    """HTTP 200, sem compressão (o limite precisa contar o que chega) e tamanho declarado
    dentro do limite."""
    if response.status_code != httpx.codes.OK:
        return False
    if response.headers.get("content-encoding", "identity") != "identity":
        return False
    declared = response.headers.get("content-length", "")
    return not (declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES)


def _parse(body: bytes, code: str) -> tuple[list[Announcement], int]:
    data = json.loads(body)
    if isinstance(data, str):  # a B3 às vezes devolve o JSON dentro de uma string
        data = json.loads(data)
    if isinstance(data, list):
        data = data[0] if len(data) == 1 else None
    if not isinstance(data, dict):
        raise _InvalidAnswerError("estrutura")
    items = data.get("cashDividends") or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise _InvalidAnswerError("lista")
    found: dict[str, Announcement] = {}
    ignored = 0
    for raw in items:
        if not isinstance(raw, dict):
            raise _InvalidAnswerError("item")
        isin = raw.get("assetIssued")
        ticker = ticker_from_isin(isin) if isinstance(isin, str) else None
        kind = _KINDS.get(str(raw.get("label", "")).strip().upper())
        if ticker is None or not ticker.startswith(code) or kind is None:
            ignored += 1  # fora do escopo: nem é validado
            continue
        pay = _day(raw.get("paymentDate"), required=False)
        if pay is None:
            ignored += 1  # anunciado sem data de pagamento ainda
            continue
        com = _day(raw.get("lastDatePrior"), required=True)
        rate = _rate(raw.get("rate"))
        approved = _day(raw.get("approvedOn"), required=False)
        if com is None or com > pay:
            raise _InvalidAnswerError("data com depois do pagamento")
        normalized = format(rate.normalize(), "f")
        ref = f"{isin}|{com.isoformat()}|{pay.isoformat()}|{kind.value}|{normalized}"
        found[ref] = Announcement(ticker, kind, rate, com, pay, approved, ref)
    return list(found.values()), ignored
