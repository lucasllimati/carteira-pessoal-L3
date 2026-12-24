"""Proventos por ação do Yahoo (sem rede): data-ex da bolsa, desdobramento desfeito e
respostas hostis."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from fractions import Fraction
from time import perf_counter

import httpx
import pytest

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


# --- desdobramentos e bonificações (ADR 0031) -----------------------------------------


def splits_of(
    payload: bytes, status: int = 200
) -> tuple[list[tuple[date, Fraction]] | None, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, content=payload)

    yahoo = YahooQuoteProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))
    return yahoo.splits({"ITSA4": BRL}).get("ITSA4"), seen


def test_splits_come_exact_and_in_order() -> None:
    found, seen = splits_of(
        body(
            [],
            splits=[
                (date(2025, 12, 19), 102, 100),
                (date(2025, 6, 2), 1, 3),
                (date(2024, 12, 3), 105, 100),
            ],
        )
    )
    assert found == [
        (date(2024, 12, 3), Fraction(21, 20)),
        (date(2025, 6, 2), Fraction(1, 3)),
        (date(2025, 12, 19), Fraction(51, 50)),
    ]
    asked = dict(seen[0].url.params)
    # O pedido é igual para todo mundo: desde 2000, sem nenhuma data da pessoa.
    assert (asked["events"], asked["period1"]) == ("split", "946598400")
    assert len(seen) == 1


def test_strange_splits_fail_and_other_currency_or_unknown_asset_is_empty() -> None:
    assert splits_of(body([], splits=[(date(2025, 6, 2), 1, 0)]))[0] is None
    assert splits_of(b"<html>")[0] is None
    assert splits_of(body([], currency="USD", splits=[(date(2025, 6, 2), 2, 1)]))[0] == []
    assert splits_of(b"", 404)[0] == []
    assert splits_of(b"", 500)[0] is None


def test_a_hostile_ratio_is_refused_without_doing_the_math() -> None:
    """A razão é 2, mas cada parte tem 900 milhões de dígitos: a conta travaria a API."""
    huge = body([], splits=[(date(2025, 6, 2), 2, 1)]).replace(
        b'"numerator": 2', b'"numerator": 2E900000000'
    )
    huge = huge.replace(b'"denominator": 1', b'"denominator": 1E900000000')
    assert b"E900000000" in huge
    started = perf_counter()
    assert splits_of(huge)[0] is None
    assert perf_counter() - started < 1


def test_splits_are_kept_for_an_hour_and_failures_are_not_kept_as_an_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[str] = []
    answer = [body([], splits=[(date(2025, 6, 2), 2, 1)]), 200]

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path.rsplit("/", 1)[-1])
        return httpx.Response(answer[1], content=answer[0])  # type: ignore[arg-type]

    now = [1000.0]
    monkeypatch.setattr("carteira.adapters.market_data.yahoo.time.monotonic", lambda: now[0])
    yahoo = YahooQuoteProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))
    first = yahoo.splits({"ITSA4": BRL})
    now[0] += 3599
    assert yahoo.splits({"ITSA4": BRL}) == first == {"ITSA4": [(date(2025, 6, 2), Fraction(2))]}
    assert asked == ["ITSA4.SA"]

    now[0] += 2
    answer[1] = 500
    assert yahoo.splits({"ITSA4": BRL}) == {"ITSA4": None}
    assert asked == ["ITSA4.SA", "ITSA4.SA"]
