"""Cotações pelo endpoint público de gráficos do Yahoo Finance.

- Ações/FIIs/ETFs da B3 (posição em BRL): símbolo `TICKER.SA`; exterior (USD): `TICKER`.
- Só o ticker sai da máquina (sem quantidade, valores ou dados pessoais), e só
  quando o usuário opta por buscar cotações.
- Host fixo, ticker validado antes de entrar na URL, timeout curto, resposta com
  tamanho máximo, cache em memória e falhas silenciosas por ativo.
- Endpoint não oficial: pode mudar sem aviso; por isso fica atrás da porta
  `QuoteProvider` e pode ser trocado (ex.: brapi com token).
"""

import json
import re
import time
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from threading import Lock

import httpx

from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money

BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
TIMEOUT_SECONDS = 5.0
CACHE_TTL_SECONDS = 60.0
MAX_RESPONSE_BYTES = 1_000_000
MAX_PARALLEL_REQUESTS = 6
_VALID_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
_USER_AGENT = "Mozilla/5.0 (compatible; carteira-pessoal)"


class YahooQuoteProvider:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=TIMEOUT_SECONDS, headers={"User-Agent": _USER_AGENT}, follow_redirects=False
        )
        self._cache: dict[tuple[str, Currency], tuple[float, Quote]] = {}
        self._lock = Lock()

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        wanted = [(t, c) for t, c in tickers.items() if _VALID_TICKER.fullmatch(t)]
        if not wanted:
            return {}
        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS) as pool:
            results = pool.map(lambda item: self._get_one(*item), wanted)
        return {quote.ticker: quote for quote in results if quote is not None}

    def _get_one(self, ticker: str, currency: Currency) -> Quote | None:
        key = (ticker, currency)
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
        if cached is not None and now - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]
        quote = self._fetch(ticker, currency)
        if quote is not None:
            with self._lock:
                self._cache[key] = (now, quote)
        return quote

    def _fetch(self, ticker: str, currency: Currency) -> Quote | None:
        symbol = f"{ticker}.SA" if currency is Currency.BRL else ticker
        try:
            response = self._client.get(BASE_URL + symbol, params={"range": "1d", "interval": "1d"})
        except httpx.HTTPError:
            return None
        if response.status_code != httpx.codes.OK or len(response.content) > MAX_RESPONSE_BYTES:
            return None
        try:
            meta = json.loads(response.content)["chart"]["result"][0]["meta"]
            if meta["currency"] != currency.value:
                return None
            price = Decimal(repr(float(meta["regularMarketPrice"])))
            change = meta.get("regularMarketChangePercent")
            return Quote(
                ticker=ticker,
                price=Money(price, currency),
                day_change_pct=None if change is None else Decimal(repr(float(change))),
                as_of=datetime.fromtimestamp(int(meta["regularMarketTime"]), tz=UTC),
            )
        except (ValueError, KeyError, IndexError, TypeError, InvalidOperation, OverflowError):
            return None
