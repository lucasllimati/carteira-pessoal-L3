"""Cotações pelo endpoint público de gráficos do Yahoo Finance.

- Ações/FIIs/ETFs da B3 (posição em BRL): símbolo `TICKER.SA`; exterior (USD): `TICKER`.
- Cripto conhecida (`domain.portfolio.classes.crypto_base`): sempre o par em dólar
  (`ETH-USD`). Na carteira em real, vezes o dólar (`BRL=X`): em dezembro de 2026 o Yahoo
  deixou de responder aos pares em real (`BTC-BRL` = 404). No histórico vale o dólar do
  dia ou, no fim de semana e em feriado, o último antes (`_rate_day`).
- Indicadores do mercado (`get_symbols`, porta `MarketIndicatorProvider`): símbolo do
  provedor como está (`BRL=X`, `^BVSP`), só os de `MARKET_SYMBOLS` e no formato
  `_VALID_MARKET_SYMBOL` (defesa em profundidade: a lista já é fixa no servidor).
- Só o ticker sai da máquina, e só quando o usuário opta por buscar cotações.
  Cookies do provedor nunca são devolvidos (evita correlacionar consultas), proxy/
  .netrc do ambiente são ignorados e o User-Agent é genérico.
- O nome do ativo vem na mesma resposta da cotação e passa por `display_name`.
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
- Também entrega os desdobramentos e bonificações (`splits`, porta `SplitHistoryProvider`,
  ADR 0031), com os mesmos limites e barras mensais (só os eventos interessam). O pedido
  é sempre desde 2000, igual para todos, e a resposta boa serve por 1 hora.
- Endpoint não oficial: pode mudar sem aviso; fica atrás das portas.
"""

import json
import logging
import re
import time
from bisect import bisect_right
from collections import OrderedDict
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import FIRST_EXCEPTION, Future, ThreadPoolExecutor, wait
from datetime import UTC, date, datetime, timedelta
from datetime import time as day_time
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from http.cookiejar import CookieJar, DefaultCookiePolicy
from threading import Lock
from urllib.parse import quote as url_quote

import httpx

from carteira.adapters.market_data.yahoo_history import (
    parse_closes,
    parse_dividends,
    parse_splits,
)
from carteira.adapters.watched_http import WatchedTransport
from carteira.domain.asset_name import display_name
from carteira.domain.market import Quote
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import crypto_base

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
# Desdobramento é raro e a busca é por clique: repetir não pede de novo os mesmos ativos.
SPLITS_TTL_SECONDS = 3600.0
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
DOLLAR = "BRL=X"
# No Yahoo, estas têm um número no código (conferido em 15/12/2026): sem ele, 404.
_CRYPTO_SYMBOLS = {"POL": "POL28321", "UNI": "UNI7083"}
# Cripto negocia todo dia e o câmbio não: fim de semana e feriados prolongados.
MAX_FX_GAP_DAYS = 7
# O câmbio de um dia útil pode demorar; menos que o `SETTLE_DAYS` de quem grava.
MAX_FX_DELAY_DAYS = 2
_FRIDAY = 4


def _ticker_symbol(ticker: str, currency: Currency) -> str:
    """Símbolo no Yahoo de um ativo da carteira: B3 (BRL) com `.SA`; cripto como par em
    dólar (BTC = BTC-USD); exterior e índices de comparação como estão."""
    if ticker in INDEX_SYMBOLS:
        return ticker
    base = crypto_base(ticker)
    if base is not None:
        return f"{_CRYPTO_SYMBOLS.get(base, base)}-{Currency.USD.value}"
    return f"{ticker}.SA" if currency is Currency.BRL else ticker


def _asset_name(ticker: str, meta: Mapping[str, object]) -> str | None:
    """Nome público que vem junto com a cotação (nenhum pedido a mais). No par de cripto
    ("Bitcoin USD"), sem a moeda."""
    name = display_name(meta.get("longName")) or display_name(meta.get("shortName"))
    return name.removesuffix(" USD") if name and crypto_base(ticker) is not None else name


def _needs_dollar(ticker: str, currency: Currency) -> bool:
    """Cripto na carteira em real: o preço vem em dólar e é convertido aqui."""
    return currency is Currency.BRL and crypto_base(ticker) is not None


def _in_reais(ticker: str, asset: Quote, dollar: Quote) -> Quote | None:
    """Cotação em dólar vezes o câmbio. A variação do dia junta as duas, e a do câmbio só
    conta se for do mesmo dia (no sábado, a do dólar é a de sexta). Câmbio velho: nada."""
    if asset.as_of - dollar.as_of > timedelta(days=MAX_FX_GAP_DAYS):
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        price = asset.price.amount * dollar.price.amount
        if not MIN_PRICE <= price < MAX_PRICE:
            return None
        change = asset.day_change_pct
        if change is not None and asset.as_of.date() == dollar.as_of.date():
            if dollar.day_change_pct is None:
                change = None
            else:
                change = _change_pct(
                    ((1 + change / 100) * (1 + dollar.day_change_pct / 100) - 1) * 100
                )
        return Quote(
            ticker=ticker,
            price=Money(price.quantize(PRICE_STEP, rounding=ROUND_HALF_EVEN), Currency.BRL),
            day_change_pct=change,
            as_of=min(asset.as_of, dollar.as_of),
            name=asset.name,
        )


def _rate_day(day: date, days: Sequence[date]) -> date | None:
    """O dia do câmbio que vale para `day` (`days` em ordem), ou `None` se ainda não dá
    para saber: um dia útil sem câmbio pode ser feriado ou só atraso do provedor, e o
    preço gravado não é corrigido depois. É feriado se já existe câmbio mais novo."""
    index = bisect_right(days, day) - 1
    if index < 0:
        return None
    gap = (day - days[index]).days
    weekend = gap <= day.weekday() - _FRIDAY  # sábado ou domingo, com o de sexta
    holiday = days[-1] > day and gap <= MAX_FX_GAP_DAYS
    return days[index] if gap == 0 or weekend or holiday else None


def _closes_in_reais(
    asset: Mapping[date, Decimal], dollar: Mapping[date, Decimal], today: date
) -> dict[date, Decimal] | None:
    """Fechamentos em dólar vezes o câmbio do dia (`_rate_day`). Antes do primeiro câmbio,
    o dia sai; nos últimos dias, espera o câmbio chegar. Câmbio com buraco é falha: quem
    guarda o histórico marcaria o período como buscado e o buraco ficaria para sempre."""
    days = sorted(dollar)
    result: dict[date, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for day, close in asset.items():
            if day < days[0]:
                continue
            rate_day = _rate_day(day, days)
            if rate_day is None:
                if (today - day).days > MAX_FX_DELAY_DAYS:
                    return None
                continue
            price = close * dollar[rate_day]
            if MIN_PRICE <= price < MAX_PRICE:
                result[day] = price.quantize(PRICE_STEP, rounding=ROUND_HALF_EVEN)
    return result or None


def _no_cookies() -> CookieJar:
    return CookieJar(policy=DefaultCookiePolicy(allowed_domains=[]))


class YahooQuoteProvider:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(5.0, pool=1.0),
            headers={"User-Agent": _USER_AGENT},
            follow_redirects=False,
            trust_env=False,
            transport=WatchedTransport(),
        )
        self._client.cookies = _no_cookies()  # o jar direto, para manter a política
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS)
        self._history_executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_HISTORY)
        self._market_executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL_MARKET)
        self._history_failed: dict[tuple[str, Currency], float] = {}
        self._dividends_failed: dict[tuple[str, Currency], float] = {}
        self._splits_failed: dict[tuple[str, Currency], float] = {}
        self._splits_cache: OrderedDict[
            tuple[str, Currency], tuple[float, list[tuple[date, Fraction]]]
        ] = OrderedDict()
        # Chave (tipo, nome, moeda): ticker da carteira e símbolo de mercado não se misturam.
        self._cache: OrderedDict[_CacheKey, tuple[float, Quote | None]] = OrderedDict()
        self._lock = Lock()
        # Histórico do câmbio: (quando, de, até, fechamentos).
        self._dollar: tuple[float, date, date, Mapping[date, Decimal]] | None = None
        self._dollar_lock = Lock()

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        wanted = [
            (t, c) for t, c in sorted(tickers.items()) if _VALID_TICKER.fullmatch(t) or t == DOLLAR
        ]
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

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        now = time.monotonic()
        with self._lock:
            kept = {t: self._splits_cache.get((t, currency)) for t, currency in assets.items()}
        fresh = {t: hit[1] for t, hit in kept.items() if hit and now - hit[0] < SPLITS_TTL_SECONDS}
        since, today = EARLIEST_QUOTE.date(), datetime.now(tz=UTC).date()
        found = self._batch(
            {t: (currency, since, today) for t, currency in assets.items() if t not in fresh},
            self._splits_one,
            self._splits_failed,
        )
        with self._lock:
            for ticker, events in found.items():
                if events is not None:
                    self._splits_cache[(ticker, assets[ticker])] = (now, events)
            while len(self._splits_cache) > CACHE_MAX_ENTRIES:
                self._splits_cache.popitem(last=False)
        return {**fresh, **found}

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
        if crypto_base(ticker) is not None:
            return []  # cripto não paga dividendo: nada a perguntar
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

    def _splits_one(
        self, ticker: str, currency: Currency, start: date, end: date, deadline: float
    ) -> list[tuple[date, Fraction]] | None:
        if crypto_base(ticker) is not None:
            return []
        params = {
            "period1": str(_epoch(start - timedelta(days=1))),
            "period2": str(_epoch(end + timedelta(days=2))),
            "interval": "1mo",
            "events": "split",
        }
        try:
            body = self._download(
                BASE_URL + url_quote(_ticker_symbol(ticker, currency), safe=""),
                deadline,
                params,
                not_found_empty=True,
                limit=MAX_HISTORY_BYTES,
            )
            if body is None:
                return None
            return [] if body == b"" else parse_splits(body, currency, start, end)
        except _DeadlineError:
            raise  # prazo da tela, não falha do ativo
        except Exception as exc:  # borda com terceiro: qualquer resposta estranha = falha
            logger.debug("splits failed for %s: %s", ticker, type(exc).__name__)
            return None

    def _history_one(
        self, ticker: str, currency: Currency, start: date, end: date, deadline: float
    ) -> dict[date, Decimal] | None:
        if not _needs_dollar(ticker, currency):
            return self._closes(_ticker_symbol(ticker, currency), currency, start, end, deadline)
        symbol = _ticker_symbol(ticker, currency)
        asset = self._closes(symbol, Currency.USD, start, end, deadline)
        if not asset:
            return asset
        since = start - timedelta(days=MAX_FX_GAP_DAYS)
        dollar = self._dollar_closes(since, end, deadline)
        # Sem o câmbio é falha (tenta de novo depois), não "ativo sem histórico".
        return _closes_in_reais(asset, dollar, datetime.now(tz=UTC).date()) if dollar else None

    def _dollar_closes(
        self, start: date, end: date, deadline: float
    ) -> Mapping[date, Decimal] | None:
        """O histórico do câmbio, um download para todas as criptos do mesmo pedido."""
        if not self._dollar_lock.acquire(timeout=max(0.0, deadline - time.monotonic())):
            raise _DeadlineError
        try:
            if self._dollar is not None:
                at, low, high, closes = self._dollar
                fresh = time.monotonic() - at < CACHE_TTL_SECONDS
                if fresh and low <= start and high >= end:
                    return closes
            found = self._closes(DOLLAR, Currency.BRL, start, end, deadline)
            if found:
                self._dollar = (time.monotonic(), start, end, found)
            return found
        finally:
            self._dollar_lock.release()

    def _closes(
        self, symbol: str, currency: Currency, start: date, end: date, deadline: float
    ) -> dict[date, Decimal] | None:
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
            logger.debug("history failed for %s: %s", symbol, type(exc).__name__)
            return None

    def _get_one(self, ticker: str, currency: Currency, deadline: float) -> Quote | None:
        return self._cached(
            ("ticker", ticker, currency), lambda: self._fetch(ticker, currency, deadline), deadline
        )

    def _get_market(self, symbol: str, currency: Currency, deadline: float) -> Quote | None:
        return self._cached(
            ("market", symbol, currency),
            lambda: self._fetch_symbol(symbol, currency, deadline, symbol),
            deadline,
        )

    def _get_dollar(self, deadline: float) -> Quote | None:
        """O câmbio da conversão, com a guarda de falha curta das cotações: um erro na faixa
        do mercado (5 minutos) não tira a cotação das criptos."""
        return self._cached(
            ("fx", DOLLAR, Currency.BRL),
            lambda: self._fetch_symbol(DOLLAR, Currency.BRL, deadline, DOLLAR),
            deadline,
        )

    def _cached(
        self, key: _CacheKey, load: Callable[[], Quote | None], deadline: float
    ) -> Quote | None:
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
            if time.monotonic() > deadline:
                return None  # a rede estourou junto com o prazo: também não é falha do ativo
            quote = None
        with self._lock:
            self._cache[key] = (now, quote)
            self._cache.move_to_end(key)
            while len(self._cache) > CACHE_MAX_ENTRIES:
                self._cache.popitem(last=False)
        return quote

    def _fetch(self, ticker: str, currency: Currency, deadline: float) -> Quote | None:
        symbol = _ticker_symbol(ticker, currency)
        if not _needs_dollar(ticker, currency):
            return self._fetch_symbol(symbol, currency, deadline, ticker)
        asset = self._fetch_symbol(symbol, Currency.USD, deadline, ticker)
        if asset is None:
            return None
        dollar = self._get_dollar(deadline)
        if dollar is None and time.monotonic() > deadline:
            raise _DeadlineError  # faltou tempo para o câmbio: não guarda como falha
        return None if dollar is None else _in_reais(ticker, asset, dollar)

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
            name=_asset_name(key, meta),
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
