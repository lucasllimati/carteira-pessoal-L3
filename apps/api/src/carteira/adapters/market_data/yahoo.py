"""Cotações pelo endpoint público de gráficos do Yahoo Finance.

- Ações/FIIs/ETFs da B3 (posição em BRL): símbolo `TICKER.SA`; exterior (USD): `TICKER`.
- Cripto conhecida (`domain.portfolio.classes.crypto_pair`): o par na moeda do ativo
  (`BTC` em real = `BTC-BRL`, `ETH` em dólar = `ETH-USD`; `BTC-USD` fica como está).
- Indicadores do mercado (`get_symbols`, porta `MarketIndicatorProvider`): símbolo do
  provedor como está (`BRL=X`, `^BVSP`), só os de `MARKET_SYMBOLS` e no formato
  `_VALID_MARKET_SYMBOL` (defesa em profundidade: a lista já é fixa no servidor).
- Só o ticker sai da máquina, e só quando o usuário opta por buscar cotações.
  Cookies do provedor nunca são devolvidos (evita correlacionar consultas), proxy/
  .netrc do ambiente são ignorados e o User-Agent é genérico.
- Limites: até MAX_QUOTED_TICKERS por chamada, prazo total TOTAL_DEADLINE_SECONDS,
  resposta lida em stream até MAX_RESPONSE_BYTES; executores próprios para as cotações,
  os indicadores e o histórico. Prazo estourado nunca é guardado como falha.
- A resposta do terceiro é validada (números finitos e plausíveis, horário em faixa
  razoável) e qualquer falha de um ativo vira "sem cotação": a porta nunca lança.
- Também entrega fechamentos diários (`daily_closes`, porta `PriceHistoryProvider`),
  com os mesmos limites; a leitura e o desajuste de desdobramentos ficam em
  `yahoo_history.py`. 404 = ativo desconhecido (resposta válida e vazia).
- Também entrega os proventos por ação na data-ex (`dividends`, porta
  `DividendHistoryProvider`), para conferir os lançados; mesmo executor do histórico,
  limites e falha guardada por ativo (lista própria).
- Endpoint não oficial: pode mudar sem aviso; fica atrás das portas.
"""

import json
import logging
import re
import time
from collections import OrderedDict
from collections.abc import Callable, Mapping
from concurrent.futures import FIRST_EXCEPTION, Future, ThreadPoolExecutor, wait
from datetime import UTC, date, datetime, timedelta
from datetime import time as day_time
from decimal import ROUND_HALF_EVEN, Decimal
from http.cookiejar import CookieJar, DefaultCookiePolicy
from threading import Lock
from urllib.parse import quote as url_quote

import httpx

from carteira.adapters.market_data.yahoo_history import parse_closes, parse_dividends
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import crypto_pair

BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
MAX_QUOTED_TICKERS = 100
TOTAL_DEADLINE_SECONDS = 8.0
CACHE_TTL_SECONDS = 60.0
FAILURE_TTL_SECONDS = 60.0
# Indicador do mercado que falhou (inclusive 429) espera mais: a faixa aparece em toda
# visão geral e não pode martelar o provedor.
MARKET_FAILURE_TTL_SECONDS = 300.0
CACHE_MAX_ENTRIES = 2048
MAX_RESPONSE_BYTES = 1_000_000
MAX_PARALLEL_REQUESTS = 6
# Histórico em executor próprio: downloads longos não passam na frente das cotações.
MAX_PARALLEL_HISTORY = 4
# Executor próprio dos indicadores: não tomam as threads das cotações das posições.
MAX_PARALLEL_MARKET = 3
# Série diária desde 2000 (~6.500 barras com abertura, máxima, mínima e volume).
MAX_HISTORY_BYTES = 4_000_000
# Ativo cujo histórico falhou (rede, 429, resposta inválida) espera antes de outra
# tentativa: não martela o provedor nem toma os lugares dos outros ativos.
HISTORY_FAILURE_TTL_SECONDS = 900.0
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
_VALID_MARKET_SYMBOL = re.compile(r"[A-Z0-9^=.\-]{1,12}")
# Únicos símbolos de mercado que podem sair: câmbio, índices, commodities e cripto.
MARKET_SYMBOLS = frozenset(
    {"BRL=X", "EURBRL=X", "^BVSP", "^GSPC", "^DJI", "^IXIC", "BZ=F", "GC=F", "BTC-USD"}
)
_USER_AGENT = "Mozilla/5.0"

logger = logging.getLogger(__name__)


class _InvalidResponseError(ValueError):
    pass


class _DeadlineError(TimeoutError):
    """O prazo total da tela acabou: não é falha do ativo e não entra no cache."""


def _change_pct(value: Decimal) -> Decimal | None:
    """Variação do dia com 4 casas, entre -100% (exclusive) e 10.000%; fora disso, nada."""
    if not value.is_finite() or abs(value) >= MAX_ABS_CHANGE_PCT:
        return None
    rounded = value.quantize(CHANGE_STEP, rounding=ROUND_HALF_EVEN)
    return rounded if rounded > MIN_CHANGE_PCT else None


def _reject_constant(name: str) -> object:
    raise _InvalidResponseError(name)


type _CacheKey = tuple[str, str, Currency]


# Índices de comparação (ADR 0015): pedidos como estão, sem `.SA`. Lista fechada: o
# símbolo não vem da pessoa.
INDEX_SYMBOLS = frozenset({"^BVSP", "^GSPC", "BRL=X"})


def _ticker_symbol(ticker: str, currency: Currency) -> str:
    """Símbolo no Yahoo de um ativo da carteira: B3 (BRL) com `.SA`; cripto como par na
    moeda do ativo (BTC em real = BTC-BRL); exterior e índices de comparação como estão."""
    if ticker in INDEX_SYMBOLS:
        return ticker
    pair = crypto_pair(ticker, currency)
    if pair is not None:
        return pair
    return f"{ticker}.SA" if currency is Currency.BRL else ticker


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
        self._client.cookies = _no_cookies()  # o jar direto, para manter a política
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS)
        self._history_executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_HISTORY)
        self._market_executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_MARKET)
        self._history_failed: dict[tuple[str, Currency], float] = {}
        self._dividends_failed: dict[tuple[str, Currency], float] = {}
        # Chave (tipo, nome, moeda): ticker da carteira e símbolo de mercado não se misturam.
        self._cache: OrderedDict[_CacheKey, tuple[float, Quote | None]] = OrderedDict()
        self._lock = Lock()

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        wanted = [(t, c) for t, c in sorted(tickers.items()) if _VALID_TICKER.fullmatch(t)]
        return self._collect(self._get_one, wanted, self._executor)

    def get_symbols(self, symbols: Mapping[str, Currency]) -> dict[str, Quote]:
        wanted = [
            (s, c)
            for s, c in sorted(symbols.items())
            if s in MARKET_SYMBOLS and _VALID_MARKET_SYMBOL.fullmatch(s)
        ]
        return self._collect(self._get_market, wanted, self._market_executor)

    def _collect(
        self,
        get: Callable[[str, Currency, float], Quote | None],
        wanted: list[tuple[str, Currency]],
        executor: ThreadPoolExecutor,
    ) -> dict[str, Quote]:
        """Busca em paralelo, dentro do prazo total; o que não chegou fica sem cotação."""
        wanted = wanted[:MAX_QUOTED_TICKERS]
        if not wanted:
            return {}
        deadline = time.monotonic() + TOTAL_DEADLINE_SECONDS
        futures: list[Future[Quote | None]] = [
            executor.submit(get, name, currency, deadline) for name, currency in wanted
        ]
        done, pending = wait(futures, timeout=TOTAL_DEADLINE_SECONDS, return_when=FIRST_EXCEPTION)
        for future in pending:
            future.cancel()  # quem já começou termina sozinho, mas o resultado é ignorado
        quotes = [f.result() for f in done if not f.cancelled() and f.exception() is None]
        return {quote.ticker: quote for quote in quotes if quote is not None}

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        return self._batch(requests, self._history_one, self._history_failed)

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]:
        return self._batch(requests, self._dividends_one, self._dividends_failed)

    def _batch[T](
        self,
        requests: Mapping[str, tuple[Currency, date, date]],
        one: Callable[[str, Currency, date, date, float], T | None],
        failures: dict[tuple[str, Currency], float],
    ) -> dict[str, T | None]:
        """Um pedido por ativo no executor do histórico, dentro do prazo total; falha
        guardada por ativo em `failures` (prazo estourado não conta)."""
        now = time.monotonic()
        with self._lock:
            failed = {key for key, at in failures.items() if now - at < HISTORY_FAILURE_TTL_SECONDS}
        valid = [
            (t, r)
            for t, r in sorted(requests.items())
            if _VALID_TICKER.fullmatch(t) or t in INDEX_SYMBOLS
        ]
        skipped = {t: None for t, r in valid if (t, r[0]) in failed}
        wanted = [(t, r) for t, r in valid if t not in skipped][:MAX_QUOTED_TICKERS]
        if not wanted:
            return dict(skipped)
        deadline = time.monotonic() + TOTAL_DEADLINE_SECONDS
        futures = {
            ticker: self._history_executor.submit(one, ticker, currency, start, end, deadline)
            for ticker, (currency, start, end) in wanted
        }
        done, pending = wait(futures.values(), timeout=TOTAL_DEADLINE_SECONDS)
        for future in pending:
            future.cancel()
        result: dict[str, T | None] = dict(skipped)
        currencies = {ticker: request[0] for ticker, request in wanted}
        with self._lock:
            for ticker, future in futures.items():
                # Não terminou no prazo (pendente, cancelado ou `_DeadlineError`): fica sem
                # série agora, mas não conta como falha do ativo (a próxima tela tenta).
                ok = future in done and not future.cancelled() and future.exception() is None
                result[ticker] = future.result() if ok else None
                key = (ticker, currencies[ticker])
                if not ok:
                    continue
                if result[ticker] is None:
                    failures[key] = time.monotonic()
                else:
                    failures.pop(key, None)
            while len(failures) > CACHE_MAX_ENTRIES:
                failures.pop(next(iter(failures)))
        return result

    def _dividends_one(
        self, ticker: str, currency: Currency, start: date, end: date, deadline: float
    ) -> list[tuple[date, Decimal]] | None:
        symbol = _ticker_symbol(ticker, currency)
        params = {
            "period1": str(_epoch(start - timedelta(days=1))),
            # Até hoje: o valor por ação vem ajustado pelos desdobramentos até hoje.
            "period2": str(_epoch(datetime.now(tz=UTC).date() + timedelta(days=2))),
            "interval": "1d",
            "events": "div,split",
        }
        try:
            body = self._download(
                BASE_URL + url_quote(symbol, safe=""),
                deadline,
                params,
                not_found_empty=True,
                limit=MAX_HISTORY_BYTES,
            )
            if body is None:
                return None
            return [] if body == b"" else parse_dividends(body, currency, start, end)
        except _DeadlineError:
            raise  # prazo da tela, não falha do ativo
        except Exception as exc:  # borda com terceiro: qualquer resposta estranha = falha
            logger.debug("dividends failed for %s: %s", ticker, type(exc).__name__)
            return None

    def _history_one(
        self, ticker: str, currency: Currency, start: date, end: date, deadline: float
    ) -> dict[date, Decimal] | None:
        symbol = _ticker_symbol(ticker, currency)
        params = {
            # Um dia de folga nas pontas: o dia da bolsa não é o dia UTC.
            "period1": str(_epoch(start - timedelta(days=1))),
            # Até hoje, sempre: o Yahoo ajusta o passado por todos os desdobramentos
            # até hoje, então os eventos depois de `end` também precisam vir.
            "period2": str(_epoch(datetime.now(tz=UTC).date() + timedelta(days=2))),
            "interval": "1d",
            "events": "split",
        }
        try:
            body = self._download(
                BASE_URL + url_quote(symbol, safe=""),
                deadline,
                params,
                not_found_empty=True,
                limit=MAX_HISTORY_BYTES,
            )
            if body is None:
                return None
            return {} if body == b"" else parse_closes(body, currency, start, end)
        except _DeadlineError:
            raise  # prazo da tela, não falha do ativo
        except Exception as exc:  # borda com terceiro: qualquer resposta estranha = falha
            logger.debug("history failed for %s: %s", ticker, type(exc).__name__)
            return None

    def _get_one(self, ticker: str, currency: Currency, deadline: float) -> Quote | None:
        return self._cached(
            ("ticker", ticker, currency), lambda: self._fetch(ticker, currency, deadline)
        )

    def _get_market(self, symbol: str, currency: Currency, deadline: float) -> Quote | None:
        return self._cached(
            ("market", symbol, currency),
            lambda: self._fetch_symbol(symbol, currency, deadline, symbol),
        )

    def _cached(self, key: _CacheKey, load: Callable[[], Quote | None]) -> Quote | None:
        """Cotação do cache (60 s, falha também) ou do provedor; falha vira `None`.

        Prazo estourado não fica no cache: a próxima tela tenta de novo.
        """
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
        if cached is not None:
            stored_at, quote = cached
            failure_ttl = MARKET_FAILURE_TTL_SECONDS if key[0] == "market" else FAILURE_TTL_SECONDS
            ttl = CACHE_TTL_SECONDS if quote is not None else failure_ttl
            if now - stored_at < ttl:
                return quote
        try:
            quote = load()
        except _DeadlineError:
            return None
        except Exception as exc:
            logger.debug("quote failed for %s: %s", key[1], type(exc).__name__)
            quote = None
        with self._lock:
            self._cache[key] = (now, quote)
            self._cache.move_to_end(key)
            while len(self._cache) > CACHE_MAX_ENTRIES:
                self._cache.popitem(last=False)
        return quote

    def _fetch(self, ticker: str, currency: Currency, deadline: float) -> Quote | None:
        return self._fetch_symbol(_ticker_symbol(ticker, currency), currency, deadline, ticker)

    def _fetch_symbol(
        self, symbol: str, currency: Currency, deadline: float, key: str
    ) -> Quote | None:
        """Cotação de `symbol` no provedor, devolvida com `ticker=key` (o nome pedido)."""
        url = BASE_URL + url_quote(symbol, safe="")
        body = self._download(url, deadline, {"range": "1d", "interval": "1d"})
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
            ticker=key,
            price=Money(price, currency),
            day_change_pct=change_pct,
            as_of=datetime.fromtimestamp(timestamp, tz=UTC),
        )

    def _download(
        self,
        url: str,
        deadline: float,
        params: Mapping[str, str],
        *,
        not_found_empty: bool = False,
        limit: int = MAX_RESPONSE_BYTES,
    ) -> bytes | None:
        """Corpo da resposta, `None` em falha; com `not_found_empty`, 404 vira `b""`.

        Fora do prazo total, `_DeadlineError` (antes do GET ou no meio da leitura).
        """
        if time.monotonic() > deadline:
            raise _DeadlineError
        with self._client.stream("GET", url, params=dict(params)) as response:
            self._client.cookies.clear()
            if not_found_empty and response.status_code == httpx.codes.NOT_FOUND:
                return b""
            if response.status_code != httpx.codes.OK:
                return None
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > limit:
                return None
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > limit:
                    return None
                if time.monotonic() > deadline:
                    raise _DeadlineError
                chunks.append(chunk)
        # 200 sem corpo é falha (não "ativo desconhecido", que é o 404 vazio).
        return b"".join(chunks) or None


def _epoch(day: date) -> int:
    return int(datetime.combine(day, day_time.min, tzinfo=UTC).timestamp())
