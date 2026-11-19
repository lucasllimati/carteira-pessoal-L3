"""Fechamentos diários do Yahoo (sem rede): datas da bolsa, desdobramentos desfeitos e
respostas hostis."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx

from carteira.adapters.market_data.yahoo import YahooQuoteProvider
from carteira.domain.money import Currency

BRL = Currency.BRL
START, END = date(2026, 1, 1), date(2026, 1, 31)


def ts(day: date, hour: int = 13) -> int:
    """Pregão da B3 às 10h (13h UTC), como o Yahoo marca o dia."""
    return int(datetime(day.year, day.month, day.day, hour, tzinfo=UTC).timestamp())


def history(
    days: list[date],
    closes: list[object],
    *,
    currency: str = "BRL",
    splits: list[tuple[date, object, object]] | None = None,
) -> bytes:
    result: dict[str, object] = {
        "meta": {"currency": currency, "gmtoffset": -10800},
        "timestamp": [ts(day) for day in days],
        "indicators": {"quote": [{"close": closes}]},
    }
    if splits:
        result["events"] = {
            "splits": {
                str(ts(day)): {"date": ts(day), "numerator": num, "denominator": den}
                for day, num, den in splits
            }
        }
    return json.dumps({"chart": {"result": [result], "error": None}}).encode()


def provider(handler: object) -> tuple[YahooQuoteProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)  # type: ignore[operator]

    return YahooQuoteProvider(client=httpx.Client(transport=httpx.MockTransport(wrapped))), seen


def closes_of(body: bytes, status: int = 200) -> dict[date, Decimal] | None:
    yahoo, _ = provider(lambda request: httpx.Response(status, content=body))
    return yahoo.daily_closes({"ITSA4": (BRL, START, END)}).get("ITSA4")


def test_closes_come_by_exchange_date_inside_the_range_skipping_gaps() -> None:
    days = [date(2025, 12, 30), date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)]

    result = closes_of(history(days, [9.5, 10.1, None, 10.123456789]))

    assert result == {date(2026, 1, 5): Decimal("10.1"), date(2026, 1, 7): Decimal("10.12345679")}


def test_request_asks_daily_closes_with_splits_for_the_period() -> None:
    yahoo, seen = provider(lambda request: httpx.Response(200, content=history([], [])))

    yahoo.daily_closes({"ITSA4": (BRL, START, END), "VOO": (Currency.USD, START, END)})

    paths = sorted(request.url.path for request in seen)
    assert paths == ["/v8/finance/chart/ITSA4.SA", "/v8/finance/chart/VOO"]
    params = seen[0].url.params
    assert (params["interval"], params["events"]) == ("1d", "split")
    assert int(params["period1"]) <= ts(START, 0) < ts(END, 23) <= int(params["period2"])


def test_split_adjustment_is_undone_before_the_split_date() -> None:
    """Desdobro 2:1 em 07/01: o Yahoo mostra 10 antes; na época o preço era 20."""
    body = history(
        [date(2026, 1, 5), date(2026, 1, 7)], [10, 10.5], splits=[(date(2026, 1, 7), 2, 1)]
    )

    assert closes_of(body) == {date(2026, 1, 5): Decimal(20), date(2026, 1, 7): Decimal("10.5")}


def test_reverse_split_adjustment_is_undone_too() -> None:
    body = history(
        [date(2026, 1, 5), date(2026, 1, 7)], [10, 11], splits=[(date(2026, 1, 7), 1, 10)]
    )

    assert closes_of(body) == {date(2026, 1, 5): Decimal(1), date(2026, 1, 7): Decimal(11)}


def test_absurd_daily_prices_are_skipped_without_losing_the_rest() -> None:
    body = history([date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)], [0, 1e12, 10])

    assert closes_of(body) == {date(2026, 1, 7): Decimal(10)}


def test_unknown_ticker_or_other_currency_is_a_valid_empty_answer() -> None:
    assert closes_of(b"{}", status=404) == {}
    assert closes_of(history([date(2026, 1, 5)], [10], currency="USD")) == {}


def test_failures_and_hostile_answers_are_none() -> None:
    assert closes_of(b"", status=500) is None
    assert closes_of(b"not json") is None
    assert (
        closes_of(b'{"chart":{"result":[{"meta":{"currency":"BRL"},"timestamp":[NaN]}]}}') is None
    )
    assert closes_of(history([date(2026, 1, 5)], [10], splits=[(date(2026, 1, 7), 0, 1)])) is None
    assert closes_of(history([date(2026, 1, 5), date(2026, 1, 6)], [10])) is None


def test_invalid_tickers_are_never_requested() -> None:
    yahoo, seen = provider(lambda request: httpx.Response(200, content=history([], [])))

    result = yahoo.daily_closes({"../X": (BRL, START, END), "ITSA4": (BRL, START, END)})

    assert set(result) == {"ITSA4"}
    assert len(seen) == 1


def test_unexpected_shapes_are_failures_not_errors() -> None:
    assert closes_of(b'{"chart":{"result":[{"meta":[]}]}}') is None
    assert closes_of(b'{"chart":{"result":["x"]}}') is None
    assert closes_of(b'{"chart":{"result":[{"meta":{"currency":"BRL","gmtoffset":true}}]}}') is None
