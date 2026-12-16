"""Adaptador Yahoo Finance com transporte HTTP simulado (sem rede)."""

import json
from datetime import UTC, datetime
from decimal import Decimal

import httpx

from carteira.adapters.market_data.yahoo import YahooQuoteProvider
from carteira.domain.money import Currency


def chart(
    symbol: str, price: float, currency: str, change: float | None = 0.737
) -> dict[str, object]:
    meta: dict[str, object] = {
        "symbol": symbol,
        "currency": currency,
        "regularMarketPrice": price,
        "regularMarketTime": 1794585179,
    }
    if change is not None:
        meta["regularMarketChangePercent"] = change
    return {"chart": {"result": [{"meta": meta}], "error": None}}


def provider(handler: object) -> tuple[YahooQuoteProvider, list[str]]:
    requested: list[str] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        return handler(request)  # type: ignore[operator]

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    return YahooQuoteProvider(client=client), requested


def test_brazilian_tickers_use_the_sa_suffix_and_parse_the_price() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=chart("ITSA4.SA", 13.67, "BRL"))

    yahoo, requested = provider(handler)

    quotes = yahoo.get_quotes({"ITSA4": Currency.BRL})

    assert requested == ["/v8/finance/chart/ITSA4.SA"]
    quote = quotes["ITSA4"]
    assert quote.price.amount == Decimal("13.67")
    assert quote.price.currency is Currency.BRL
    assert quote.day_change_pct == Decimal("0.737")
    assert quote.as_of == datetime.fromtimestamp(1794585179, tz=UTC)


def test_us_tickers_are_requested_as_is() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=chart("VOO", 689.74, "USD", change=None))

    yahoo, requested = provider(handler)

    quotes = yahoo.get_quotes({"VOO": Currency.USD})

    assert requested == ["/v8/finance/chart/VOO"]
    assert quotes["VOO"].price.amount == Decimal("689.74")
    assert quotes["VOO"].day_change_pct is None


def test_failures_are_skipped_without_raising() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "BAD1" in request.url.path:
            return httpx.Response(
                404, json={"chart": {"result": None, "error": {"code": "Not Found"}}}
            )
        if "BAD2" in request.url.path:
            return httpx.Response(200, content=b"not json")
        if "BAD3" in request.url.path:
            raise httpx.ConnectTimeout("timeout")
        if "BAD4" in request.url.path:
            return httpx.Response(200, json=chart("BAD4", 1.0, "EUR"))
        return httpx.Response(200, json=chart("OK3.SA", 1.0, "BRL"))

    yahoo, _ = provider(handler)

    quotes = yahoo.get_quotes(
        {
            "BAD1": Currency.BRL,
            "BAD2": Currency.BRL,
            "BAD3": Currency.BRL,
            "BAD4": Currency.BRL,
            "OK3": Currency.BRL,
        }
    )

    assert set(quotes) == {"OK3"}


def test_invalid_tickers_are_never_requested() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=chart("X", 1.0, "BRL"))

    yahoo, requested = provider(handler)

    quotes = yahoo.get_quotes({"../../evil": Currency.BRL, "A?b=1": Currency.BRL})

    assert quotes == {}
    assert requested == []


def test_quotes_are_cached_for_a_while() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json=chart("ITSA4.SA", 13.67, "BRL"))

    yahoo, _ = provider(handler)

    yahoo.get_quotes({"ITSA4": Currency.BRL})
    yahoo.get_quotes({"ITSA4": Currency.BRL})

    assert calls == 1


def test_oversized_response_is_ignored() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = chart("ITSA4.SA", 13.67, "BRL")
        payload["padding"] = "x" * 2_000_000
        return httpx.Response(200, content=json.dumps(payload).encode())

    yahoo, _ = provider(handler)

    assert yahoo.get_quotes({"ITSA4": Currency.BRL}) == {}


def raw_chart(price: str, change: str = "0.5", when: str = "1794585179") -> bytes:
    return (
        '{"chart":{"result":[{"meta":{"symbol":"ITSA4.SA","currency":"BRL",'
        f'"regularMarketPrice":{price},"regularMarketChangePercent":{change},'
        f'"regularMarketTime":{when}}}}}]}}}}'
    ).encode()


import pytest  # noqa: E402


@pytest.mark.parametrize(
    "payload",
    [
        raw_chart("NaN"),
        raw_chart("Infinity"),
        raw_chart("-5"),
        raw_chart("0"),
        raw_chart("1e308"),
        raw_chart("10", change="Infinity"),
        raw_chart("10", change="NaN"),
        raw_chart("10", when="-99999999999"),
        raw_chart("1E-999999"),
        raw_chart("0.000000001"),
        b"[" * 100_000,
    ],
)
def test_hostile_or_absurd_responses_are_skipped(payload: bytes) -> None:
    yahoo, _ = provider(lambda request: httpx.Response(200, content=payload))

    assert yahoo.get_quotes({"ITSA4": Currency.BRL}) == {}


def test_declared_oversized_response_is_not_downloaded() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-length": "50000000"}, content=b"{}")

    yahoo, _ = provider(handler)

    assert yahoo.get_quotes({"ITSA4": Currency.BRL}) == {}


def test_cookies_set_by_the_provider_are_never_sent_back() -> None:
    seen: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("cookie"))
        return httpx.Response(
            200, json=chart("X.SA", 1.0, "BRL"), headers={"set-cookie": "A1=tracking; Path=/"}
        )

    yahoo, _ = provider(handler)

    yahoo.get_quotes({"AAA3": Currency.BRL})
    yahoo.get_quotes({"BBB3": Currency.BRL})

    assert seen == [None, None]


def test_number_of_quoted_tickers_is_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.adapters.market_data import yahoo as module  # noqa: PLC0415

    monkeypatch.setattr(module, "MAX_QUOTED_TICKERS", 2)
    yahoo, requested = provider(lambda request: httpx.Response(200, json=chart("X", 1.0, "BRL")))

    yahoo.get_quotes({"AAA3": Currency.BRL, "BBB3": Currency.BRL, "CCC3": Currency.BRL})

    assert len(requested) == 2


def test_failures_are_cached_briefly() -> None:
    yahoo, requested = provider(lambda request: httpx.Response(500))

    yahoo.get_quotes({"AAA3": Currency.BRL})
    yahoo.get_quotes({"AAA3": Currency.BRL})

    assert len(requested) == 1


def test_overall_deadline_returns_what_finished(monkeypatch: pytest.MonkeyPatch) -> None:
    import time  # noqa: PLC0415

    from carteira.adapters.market_data import yahoo as module  # noqa: PLC0415

    monkeypatch.setattr(module, "TOTAL_DEADLINE_SECONDS", 0.3)

    def handler(request: httpx.Request) -> httpx.Response:
        if "SLOW3" in request.url.path:
            time.sleep(1.5)
        return httpx.Response(200, json=chart("X", 1.0, "BRL"))

    yahoo, _ = provider(handler)
    started = time.monotonic()

    quotes = yahoo.get_quotes({"FAST3": Currency.BRL, "SLOW3": Currency.BRL})

    assert time.monotonic() - started < 1.2
    assert set(quotes) == {"FAST3"}


def test_absurd_day_change_is_dropped_but_price_is_kept() -> None:
    yahoo, _ = provider(
        lambda request: httpx.Response(200, content=raw_chart("10", change="99999"))
    )

    quote = yahoo.get_quotes({"ITSA4": Currency.BRL})["ITSA4"]

    assert quote.price.amount == Decimal("10")
    assert quote.day_change_pct is None


@pytest.mark.parametrize("change", ["-100", "-150", "-99.99999999999999999999999999999999999999"])
def test_day_change_of_minus_100_or_less_is_dropped(change: str) -> None:
    """-99,99...% arredonda para -100%: a base da variação em dinheiro iria a zero."""
    yahoo, _ = provider(lambda request: httpx.Response(200, content=raw_chart("10", change=change)))

    assert yahoo.get_quotes({"ITSA4": Currency.BRL})["ITSA4"].day_change_pct is None


def test_price_and_day_change_keep_a_bounded_number_of_decimals() -> None:
    payload = raw_chart("13.123456789123456789", change="0.12345678901234567890123")
    yahoo, _ = provider(lambda request: httpx.Response(200, content=payload))

    quote = yahoo.get_quotes({"ITSA4": Currency.BRL})["ITSA4"]

    assert quote.price.amount == Decimal("13.12345679")
    assert quote.day_change_pct == Decimal("0.1235")


def test_cache_expires_and_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.adapters.market_data import yahoo as module  # noqa: PLC0415

    monkeypatch.setattr(module, "CACHE_TTL_SECONDS", 0.0)
    monkeypatch.setattr(module, "CACHE_MAX_ENTRIES", 1)
    yahoo, requested = provider(lambda request: httpx.Response(200, json=chart("X", 1.0, "BRL")))

    yahoo.get_quotes({"AAA3": Currency.BRL})
    yahoo.get_quotes({"AAA3": Currency.BRL})
    yahoo.get_quotes({"BBB3": Currency.BRL})

    assert len(requested) == 3
    assert len(yahoo._cache) == 1


@pytest.mark.parametrize(
    ("symbol", "currency", "price"),
    [
        ("BRL=X", Currency.BRL, 5.4321),
        ("^BVSP", Currency.BRL, 128765.43),
        ("BTC-USD", Currency.USD, 98765.12),
    ],
)
def test_market_symbols_are_requested_as_is_without_the_sa_suffix(
    symbol: str, currency: Currency, price: float
) -> None:
    yahoo, requested = provider(
        lambda request: httpx.Response(200, json=chart(symbol, price, currency.value))
    )

    quotes = yahoo.get_symbols({symbol: currency})

    assert requested == [f"/v8/finance/chart/{symbol}"]
    assert quotes[symbol].price.amount == Decimal(str(price))
    assert quotes[symbol].price.currency is currency


@pytest.mark.parametrize(
    "symbol",
    ["ITSA4", "PETR4.SA", "AAPL", "^bvsp", "../../evil", "^BVSP?x=1", "BRL=X/../A", "^" * 13, ""],
)
def test_symbols_outside_the_list_or_the_format_are_never_requested(symbol: str) -> None:
    yahoo, requested = provider(lambda request: httpx.Response(200, json=chart("X", 1.0, "BRL")))

    quotes = yahoo.get_symbols({symbol: Currency.BRL})

    assert quotes == {}
    assert requested == []


def test_symbols_with_an_invalid_format_are_refused_even_if_listed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from carteira.adapters.market_data import yahoo as module  # noqa: PLC0415

    monkeypatch.setattr(module, "MARKET_SYMBOLS", frozenset({"../x", "A?B=1", "^BVSP"}))
    yahoo, requested = provider(
        lambda request: httpx.Response(200, json=chart("^BVSP", 1.0, "BRL"))
    )

    quotes = yahoo.get_symbols({"../x": Currency.BRL, "A?B=1": Currency.BRL, "^BVSP": Currency.BRL})

    assert set(quotes) == {"^BVSP"}
    assert requested == ["/v8/finance/chart/^BVSP"]


def test_market_symbol_in_another_currency_is_skipped() -> None:
    yahoo, _ = provider(lambda request: httpx.Response(200, json=chart("^GSPC", 6000.5, "USD")))

    assert yahoo.get_symbols({"^GSPC": Currency.BRL}) == {}


def test_market_symbols_are_cached_and_failures_never_raise() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "GC=F" in request.url.path:
            raise httpx.ConnectTimeout("timeout")
        return httpx.Response(200, json=chart("BZ=F", 80.25, "USD"))

    yahoo, requested = provider(handler)
    wanted = {"BZ=F": Currency.USD, "GC=F": Currency.USD}

    first = yahoo.get_symbols(wanted)
    second = yahoo.get_symbols(wanted)

    assert set(first) == set(second) == {"BZ=F"}
    assert sorted(requested) == ["/v8/finance/chart/BZ=F", "/v8/finance/chart/GC=F"]


def test_a_quote_past_the_overall_deadline_is_not_requested_nor_cached() -> None:
    """Prazo estourado não é falha do ativo: a próxima tela busca de novo."""
    import time  # noqa: PLC0415

    yahoo, requested = provider(lambda request: httpx.Response(200, json=chart("X", 1.0, "BRL")))

    late = yahoo._get_one("AAA3", Currency.BRL, time.monotonic() - 1)
    quotes = yahoo.get_quotes({"AAA3": Currency.BRL})

    assert late is None
    assert requested == ["/v8/finance/chart/AAA3.SA"]
    assert "AAA3" in quotes


def test_every_indicator_symbol_is_in_the_market_allowlist() -> None:
    from carteira.adapters.market_data.yahoo import MARKET_SYMBOLS  # noqa: PLC0415
    from carteira.application.market import INDICATORS  # noqa: PLC0415

    assert {item.symbol for item in INDICATORS} <= MARKET_SYMBOLS


def test_market_failures_are_kept_longer_than_quote_failures(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Indicador com 429 não é pedido de novo a cada minuto (bloqueio do IP)."""
    from carteira.adapters.market_data import yahoo as module  # noqa: PLC0415

    clock = [1000.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    yahoo, requested = provider(lambda request: httpx.Response(429))

    yahoo.get_symbols({"^BVSP": Currency.BRL})
    yahoo.get_quotes({"AAA3": Currency.BRL})
    clock[0] += module.FAILURE_TTL_SECONDS + 1
    yahoo.get_symbols({"^BVSP": Currency.BRL})
    yahoo.get_quotes({"AAA3": Currency.BRL})

    assert requested.count("/v8/finance/chart/^BVSP") == 1
    assert requested.count("/v8/finance/chart/AAA3.SA") == 2


def test_no_cookie_stays_in_the_jar() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=chart("X.SA", 1.0, "BRL"), headers={"set-cookie": "A1=tracking; Path=/"}
        )

    yahoo, _ = provider(handler)

    yahoo.get_quotes({"AAA3": Currency.BRL})

    assert len(yahoo._client.cookies.jar) == 0


def crypto(
    *, dollar: httpx.Response | None = None, dollar_day: int = 0
) -> tuple[YahooQuoteProvider, list[str]]:
    """BTC a US$ 45.000 (-2%) e o dólar a R$ 5,80 (+1%), `dollar_day` dias antes."""
    fx = chart("BRL=X", 5.8, "BRL", change=1.0)
    fx["chart"]["result"][0]["meta"]["regularMarketTime"] -= dollar_day * 86_400  # type: ignore[index]

    def handler(request: httpx.Request) -> httpx.Response:
        if "BRL" in request.url.path:
            return dollar or httpx.Response(200, json=fx)
        return httpx.Response(200, json=chart("BTC-USD", 45000, "USD", change=-2.0))

    return provider(handler)


@pytest.mark.parametrize("ticker", ["BTC", "BTC-USD", "BTC-BRL"])
def test_crypto_in_reais_is_the_dollar_pair_times_the_exchange_rate(ticker: str) -> None:
    """O Yahoo não responde mais a BTC-BRL (404)."""
    yahoo, requested = crypto()

    quote = yahoo.get_quotes({ticker: Currency.BRL})[ticker]

    assert requested == ["/v8/finance/chart/BTC-USD", "/v8/finance/chart/BRL=X"]
    assert quote.price.amount == Decimal(261_000)
    assert quote.price.currency is Currency.BRL
    assert quote.day_change_pct == Decimal("-1.02")  # 0,98 x 1,01


def test_crypto_in_dollars_needs_no_exchange_rate() -> None:
    yahoo, requested = crypto()

    quote = yahoo.get_quotes({"BTC": Currency.USD})["BTC"]

    assert requested == ["/v8/finance/chart/BTC-USD"]
    assert (quote.price.amount, quote.price.currency) == (Decimal(45_000), Currency.USD)


def test_crypto_with_a_numbered_code_is_asked_by_it() -> None:
    yahoo, requested = crypto()

    yahoo.get_quotes({"UNI": Currency.USD})

    assert requested == ["/v8/finance/chart/UNI7083-USD"]


def test_the_rate_of_friday_does_not_move_the_crypto_of_sunday() -> None:
    yahoo, _ = crypto(dollar_day=2)

    quote = yahoo.get_quotes({"BTC": Currency.BRL})["BTC"]

    assert quote.day_change_pct == Decimal(-2)
    assert quote.as_of == datetime.fromtimestamp(1794585179 - 2 * 86_400, tz=UTC)


def test_crypto_without_a_recent_exchange_rate_has_no_quote() -> None:
    for yahoo, _ in (crypto(dollar=httpx.Response(500)), crypto(dollar_day=8)):
        assert yahoo.get_quotes({"BTC": Currency.BRL}) == {}


def test_a_failed_dollar_indicator_does_not_block_the_crypto() -> None:
    answers = [httpx.Response(500), httpx.Response(200, json=chart("BRL=X", 5.8, "BRL"))]

    def handler(request: httpx.Request) -> httpx.Response:
        if "BRL" in request.url.path:
            return answers.pop(0)
        return httpx.Response(200, json=chart("BTC-USD", 45000, "USD"))

    yahoo, _ = provider(handler)

    assert yahoo.get_symbols({"BRL=X": Currency.BRL}) == {}
    assert "BTC" in yahoo.get_quotes({"BTC": Currency.BRL})


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        ({"longName": "Itaúsa S.A.", "shortName": "ITAUSA PN"}, "Itaúsa"),
        ({"shortName": "Exemplo Holding"}, "Exemplo Holding"),
        ({"longName": ["x"], "shortName": {"a": 1}}, None),
        ({"longName": "x\u202ey"}, None),
        ({}, None),
    ],
)
def test_the_public_name_comes_with_the_quote_and_never_blocks_the_price(
    names: dict[str, object], expected: str | None
) -> None:
    body = chart("ITSA4.SA", 13.67, "BRL")
    body["chart"]["result"][0]["meta"].update(names)  # type: ignore[index]
    yahoo, requested = provider(lambda _: httpx.Response(200, json=body))

    quote = yahoo.get_quotes({"ITSA4": Currency.BRL})["ITSA4"]

    assert (quote.name, quote.price.amount) == (expected, Decimal("13.67"))
    assert len(requested) == 1


def test_crypto_name_drops_the_currency_of_the_pair() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        crypto = "BTC" in request.url.path
        body = chart("X", 100.0 if crypto else 5.0, "USD" if crypto else "BRL")
        body["chart"]["result"][0]["meta"]["longName"] = (  # type: ignore[index]
            "Bitcoin USD" if crypto else "USD/BRL"
        )
        return httpx.Response(200, json=body)

    yahoo, _ = provider(handler)

    assert yahoo.get_quotes({"BTC": Currency.BRL})["BTC"].name == "Bitcoin"
