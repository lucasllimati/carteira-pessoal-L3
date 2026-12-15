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


@pytest.mark.parametrize(
    ("ticker", "currency", "symbol"),
    [
        ("BTC", Currency.BRL, "BTC-BRL"),
        ("ETH", Currency.USD, "ETH-USD"),
        ("BTC-USD", Currency.USD, "BTC-USD"),
        ("SOL-BRL", Currency.BRL, "SOL-BRL"),
    ],
)
def test_crypto_is_asked_as_the_pair_in_the_asset_currency(
    ticker: str, currency: Currency, symbol: str
) -> None:
    """Cripto não tem `.SA`: o Yahoo cota o par (BTC-BRL, ETH-USD) na moeda do ativo."""
    yahoo, requested = provider(
        lambda request: httpx.Response(200, json=chart(symbol, 512345.67, currency.value))
    )

    quotes = yahoo.get_quotes({ticker: currency})

    assert requested == [f"/v8/finance/chart/{symbol}"]
    assert quotes[ticker].price.amount == Decimal("512345.67")
