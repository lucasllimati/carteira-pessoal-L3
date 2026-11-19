"""Cotações pelo endpoint público de gráficos do Yahoo Finance.

- Ações/FIIs/ETFs da B3 (posição em BRL): símbolo `TICKER.SA`; exterior (USD): `TICKER`.
- Só o ticker sai da máquina, e só quando o usuário opta por buscar cotações.
  Cookies do provedor nunca são devolvidos (evita correlacionar consultas), proxy/
  .netrc do ambiente são ignorados e o User-Agent é genérico.
- Limites: até MAX_QUOTED_TICKERS por chamada, prazo total TOTAL_DEADLINE_SECONDS,
  resposta lida em stream até MAX_RESPONSE_BYTES, executor compartilhado.
- A resposta do terceiro é validada (números finitos e plausíveis, horário em faixa
  razoável) e qualquer falha de um ativo vira "sem cotação": a porta nunca lança.
- Endpoint não oficial: pode mudar sem aviso; fica atrás da porta `QuoteProvider`.
"""

import json
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Mapping
from concurrent.futures import FIRST_EXCEPTION, Future, ThreadPoolExecutor, wait
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from http.cookiejar import CookieJar, DefaultCookiePolicy
from threading import Lock

import httpx

from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
MAX_QUOTED_TICKERS = 100
TOTAL_DEADLINE_SECONDS = 8.0
CACHE_TTL_SECONDS = 60.0
FAILURE_TTL_SECONDS = 60.0
CACHE_MAX_ENTRIES = 2048
MAX_RESPONSE_BYTES = 1_000_000
MAX_PARALLEL_REQUESTS = 6
MAX_PRICE = Decimal(10) ** 9
# Escala do preço no banco (NUMERIC(20, 8)): abaixo disso a cotação é tratada como inválida.
MIN_PRICE = Decimal("0.00000001")
MAX_ABS_CHANGE_PCT = Decimal(10) ** 4
# Casas guardadas: o terceiro não manda números com centenas de dígitos para as contas.
PRICE_STEP = Decimal("0.00000001")
CHANGE_STEP = Decimal("0.0001")
MIN_CHANGE_PCT = Decimal(-100)  # -100% zera o preço anterior: variação impossível
EARLIEST_QUOTE = datetime(2000, 1, 1, tzinfo=UTC)
_VALID_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
_USER_AGENT = "Mozilla/5.0"

logger = logging.getLogger(__name__)


class _InvalidResponseError(ValueError):
    pass


def _change_pct(value: Decimal) -> Decimal | None:
    """Variação do dia com 4 casas, entre -100% (exclusive) e 10.000%; fora disso, nada."""
    if not value.is_finite() or abs(value) >= MAX_ABS_CHANGE_PCT:
        return None
    rounded = value.quantize(CHANGE_STEP, rounding=ROUND_HALF_EVEN)
    return rounded if rounded > MIN_CHANGE_PCT else None


def _reject_constant(name: str) -> object:
    raise _InvalidResponseError(name)


def _no_cookies() -> CookieJar:
    return CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))


class YahooQuoteProvider:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(5.0, pool=1.0),
            headers={"User-Agent": _USER_AGENT},
            follow_redirects=False,
            trust_env=False,
        )
        self._client.cookies = httpx.Cookies(_no_cookies())
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS)
        self._cache: OrderedDict[tuple[str, Currency], tuple[float, Quote | None]] = OrderedDict()
        self._lock = Lock()

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        wanted = [(t, c) for t, c in sorted(tickers.items()) if _VALID_TICKER.fullmatch(t)]
        wanted = wanted[:MAX_QUOTED_TICKERS]
        if not wanted:
            return {}
        deadline = time.monotonic() + TOTAL_DEADLINE_SECONDS
        futures: list[Future[Quote | None]] = [
            self._executor.submit(self._get_one, ticker, currency, deadline)
            for ticker, currency in wanted
        ]
        done, pending = wait(futures, timeout=TOTAL_DEADLINE_SECONDS, return_when=FIRST_EXCEPTION)
        for future in pending:
            future.cancel()  # quem já começou termina sozinho, mas o resultado é ignorado
        quotes = [f.result() for f in done if not f.cancelled() and f.exception() is None]
        return {quote.ticker: quote for quote in quotes if quote is not None}

    def _get_one(self, ticker: str, currency: Currency, deadline: float) -> Quote | None:
        key = (ticker, currency)
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
        if cached is not None:
            stored_at, quote = cached
            ttl = CACHE_TTL_SECONDS if quote is not None else FAILURE_TTL_SECONDS
            if now - stored_at < ttl:
                return quote
        try:
            quote = self._fetch(ticker, currency, deadline)
        except Exception as exc:
            logger.debug("quote failed for %s: %s", ticker, type(exc).__name__)
            quote = None
        with self._lock:
            self._cache[key] = (now, quote)
            self._cache.move_to_end(key)
            while len(self._cache) > CACHE_MAX_ENTRIES:
                self._cache.popitem(last=False)
        return quote

    def _fetch(self, ticker: str, currency: Currency, deadline: float) -> Quote | None:
        symbol = f"{ticker}.SA" if currency is Currency.BRL else ticker
        body = self._download(BASE_URL + symbol, deadline)
        if body is None:
            return None
        meta = json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
        meta = meta["chart"]["result"][0]["meta"]
        if meta["currency"] != currency.value:
            return None
        price = Decimal(str(meta["regularMarketPrice"]))
        if not price.is_finite() or not MIN_PRICE <= price < MAX_PRICE:
            return None
        price = price.quantize(PRICE_STEP, rounding=ROUND_HALF_EVEN)
        change = meta.get("regularMarketChangePercent")
        change_pct = None if change is None else _change_pct(Decimal(str(change)))
        timestamp = int(meta["regularMarketTime"])
        latest = datetime.now(tz=UTC) + timedelta(days=1)
        if not EARLIEST_QUOTE.timestamp() <= timestamp <= latest.timestamp():
            return None
        return Quote(
            ticker=ticker,
            price=Money(price, currency),
            day_change_pct=change_pct,
            as_of=datetime.fromtimestamp(timestamp, tz=UTC),
        )

    def _download(self, url: str, deadline: float) -> bytes | None:
        params = {"range": "1d", "interval": "1d"}
        with self._client.stream("GET", url, params=params) as response:
            self._client.cookies.clear()
            if response.status_code != httpx.codes.OK:
                return None
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
                return None
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_RESPONSE_BYTES or time.monotonic() > deadline:
                    return None
                chunks.append(chunk)
        return b"".join(chunks)
