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
