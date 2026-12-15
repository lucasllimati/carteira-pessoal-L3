"""Proventos por ação do Yahoo (sem rede): data-ex da bolsa, desdobramento desfeito e
respostas hostis."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx

from carteira.adapters.market_data.yahoo import YahooQuoteProvider
from carteira.domain.money import Currency

BRL = Currency.BRL
START, END = date(2025, 1, 1), date(2026, 6, 30)


def ts(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, 13, tzinfo=UTC).timestamp())


def body(
    dividends: list[tuple[date, object]],
    *,
    currency: str = "BRL",
    splits: list[tuple[date, int, int]] | None = None,
) -> bytes:
    events: dict[str, object] = {
        "dividends": {
            f"{ts(day)}-{index}": {"date": ts(day), "amount": amount}
            for index, (day, amount) in enumerate(dividends)
        }
    }
    if splits:
        events["splits"] = {
            str(ts(day)): {"date": ts(day), "numerator": num, "denominator": den}
            for day, num, den in splits
        }
    result = {"meta": {"currency": currency, "gmtoffset": -10800}, "events": events}
    return json.dumps({"chart": {"result": [result]}}).encode()


def dividends_of(
    payload: bytes, status: int = 200
) -> tuple[list[tuple[date, Decimal]] | None, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, content=payload)

    yahoo = YahooQuoteProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))
    return yahoo.dividends({"ITSA4": (BRL, START, END)}).get("ITSA4"), seen


def test_dividends_come_by_ex_date_inside_the_range_and_ask_for_events() -> None:
    found, seen = dividends_of(
        body([(date(2024, 12, 2), 0.1), (date(2025, 3, 3), 0.25), (date(2025, 3, 3), 0.05)])
    )

    assert found == [(date(2025, 3, 3), Decimal("0.30000000"))]
    assert seen[0].url.params["events"] == "div,split"
    assert seen[0].url.path.endswith("/ITSA4.SA")


def test_split_after_the_ex_date_is_undone() -> None:
    # Desdobramento 1:2 depois: o Yahoo mostra 0,10 por ação de hoje = 0,20 da época.
    found, _ = dividends_of(body([(date(2025, 3, 3), 0.1)], splits=[(date(2025, 6, 2), 2, 1)]))

    assert found == [(date(2025, 3, 3), Decimal("0.20000000"))]


def test_other_currency_or_unknown_ticker_is_an_empty_answer() -> None:
    assert dividends_of(body([(date(2025, 3, 3), 1)], currency="USD"))[0] == []
    assert dividends_of(b"", status=404)[0] == []


def test_hostile_responses_are_a_failure_without_raising() -> None:
    assert dividends_of(b"{nope")[0] is None
    hostile = json.dumps(
        {
            "chart": {
                "result": [
                    {
                        "meta": {"currency": "BRL", "gmtoffset": 0},
                        "events": {"dividends": {"x": {"date": "hoje", "amount": 1}}},
                    }
                ]
            }
        }
    ).encode()
    assert dividends_of(hostile)[0] is None


def test_absurd_amounts_are_skipped() -> None:
    found, _ = dividends_of(body([(date(2025, 3, 3), -1), (date(2025, 4, 1), 1e12)]))

    assert found == []


def test_future_ex_date_is_skipped_without_failing_the_asset() -> None:
    found, _ = dividends_of(body([(date(2025, 3, 3), 0.1), (date(2100, 1, 4), 0.2)]))

    assert found == [(date(2025, 3, 3), Decimal("0.10000000"))]


def test_crypto_has_no_dividends_and_nothing_is_asked() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(404)

    yahoo = YahooQuoteProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))

    assert yahoo.dividends({"BTC": (BRL, START, END)}) == {"BTC": []}
    assert seen == []
