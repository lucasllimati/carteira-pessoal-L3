"""Setor e segmento de empresas pela busca pública do Yahoo (ADR 0012).

- Serve ao que a B3 não responde: BDRs, stocks, REITs e a ação que falhou lá. Um pedido por
  ativo, só com o código; nada de quantidade nem valor.
- Mesmas proteções de `b3_http` (sem cookies, proxy, redirecionamento nem compressão, até
  2 MB) com host fixo e prazo total de 20 s.
- Só vale a linha com o **mesmo símbolo** pedido. Setor fora da lista é descartado; segmento
  sem tradução fica em inglês, depois de limpo pelo domínio. Fundo e cripto vêm sem setor.
- Cache por ativo de um dia; falha espera 10 minutos. Nunca lança.
"""

import json
import re
import time
from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor

import httpx

from carteira.adapters.market_data.b3_http import TimedCache, download, no_cookie_client
from carteira.adapters.market_data.yahoo_industries import INDUSTRIES, SECTORS
from carteira.domain.money import Currency
from carteira.domain.portfolio.profile import (
    MAX_SEGMENT,
    Industry,
    IndustryFetch,
    InvalidProfileError,
    clean_label,
)

BASE_URL = "https://query1.finance.yahoo.com"
MAX_TICKERS = 100
MAX_PARALLEL = 4
TOTAL_DEADLINE_SECONDS = 20.0
CACHE_SECONDS = 86_400.0
FAILURE_SECONDS = 600.0
_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
_DASH = re.compile("\\s*[\N{HYPHEN}-\N{HORIZONTAL BAR}]\\s*")


_ANSWERED = True  # marca do cache de respostas sem setor


class YahooProfileProvider:
    def __init__(
        self, client: httpx.Client | None = None, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._client = no_cookie_client(client)
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL)
        self._clock = clock
        self._cache: TimedCache[str, Industry] = TimedCache(
            ok_seconds=CACHE_SECONDS, failed_seconds=FAILURE_SECONDS, clock=clock
        )
        # Respondeu, mas sem setor (fundo, cripto, código desconhecido): vale um dia também.
        self._empty: TimedCache[str, bool] = TimedCache(
            ok_seconds=CACHE_SECONDS, failed_seconds=0.0, clock=clock
        )

    def companies(self, tickers: Mapping[str, Currency]) -> IndustryFetch:
        """Setor e segmento por código de negociação (não pelo de 4 letras)."""
        wanted = [(t, c) for t, c in sorted(tickers.items()) if _TICKER.fullmatch(t)]
        asked = wanted[:MAX_TICKERS]
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        results = list(
            self._executor.map(lambda item: self._one(item[0], item[1], deadline), asked)
        )
        found = {t: item for (t, _), item in zip(asked, results, strict=True) if item}
        return IndustryFetch(found, sorted(set(tickers) - set(found)))

    def _one(self, ticker: str, currency: Currency, deadline: float) -> Industry | None:
        symbol = f"{ticker}.SA" if currency is Currency.BRL else ticker
        fresh, item = self._cache.get(symbol)
        if fresh:
            return item
        if self._empty.get(symbol)[0]:
            return None
        answered, item = self._fetch(symbol, deadline)
        if answered and item is None:
            self._empty.put(symbol, _ANSWERED)
            return None
        if item is None and self._clock() > deadline:
            return None  # prazo total estourado não é falha do ativo: não guarda
        self._cache.put(symbol, item)
        return item

    def _fetch(self, symbol: str, deadline: float) -> tuple[bool, Industry | None]:
        """(o Yahoo respondeu no formato esperado, setor e segmento se houver)."""
        body = download(
            self._client,
            f"/v1/finance/search?q={symbol}&quotesCount=5&newsCount=0",
            deadline=deadline,
            clock=self._clock,
            base_url=BASE_URL,
        )
        if body is None:
            return False, None
        try:
            data = json.loads(body)
        except (ValueError, RecursionError):
            return False, None
        quotes = data.get("quotes") if isinstance(data, dict) else None
        if not isinstance(quotes, list):
            return False, None
        for row in quotes:
            if isinstance(row, dict) and row.get("symbol") == symbol:
                return True, _industry(row.get("sector"), row.get("industry"))
        return True, None


def _industry(raw_sector: object, raw_industry: object) -> Industry | None:
    if not isinstance(raw_sector, str) or not isinstance(raw_industry, str):
        return None
    sector = SECTORS.get(raw_sector)
    name = _DASH.sub(" - ", raw_industry)
    try:
        segment = INDUSTRIES.get(name) or clean_label(name, MAX_SEGMENT)
    except InvalidProfileError:
        return None
    return Industry(sector, sector, segment) if sector and segment else None
