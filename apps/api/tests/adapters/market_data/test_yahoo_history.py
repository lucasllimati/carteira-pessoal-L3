"""Fechamentos diários do Yahoo (sem rede): datas da bolsa, desdobramentos desfeitos e
respostas hostis."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

import httpx
import pytest

from carteira.adapters.market_data.yahoo import YahooQuoteProvider, _closes_in_reais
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


def test_older_range_still_sees_splits_until_today() -> None:
    """O Yahoo ajusta o passado por todos os desdobramentos até hoje: o pedido de um
    trecho antigo precisa trazer os eventos até hoje para desfazer o ajuste."""
    yahoo, seen = provider(lambda request: httpx.Response(200, content=history([], [])))

    yahoo.daily_closes({"ITSA4": (BRL, date(2021, 1, 1), date(2021, 12, 31))})

    assert int(seen[0].url.params["period2"]) >= int(datetime.now(tz=UTC).timestamp())


def test_split_after_the_requested_range_is_undone_too() -> None:
    body = history(
        [date(2026, 1, 5), date(2026, 3, 10)],
        [10, 21],
        splits=[(date(2026, 3, 2), 2, 1)],
    )

    assert closes_of(body) == {date(2026, 1, 5): Decimal(20)}


def test_empty_ok_answer_is_a_failure_not_an_empty_history() -> None:
    assert closes_of(b"", status=200) is None


def test_bars_before_2000_are_skipped_not_a_failure() -> None:
    old = date(1999, 12, 1)
    body = history([old, date(2026, 1, 5)], [5, 10], splits=[(old, 2, 1)])

    assert closes_of(body) == {date(2026, 1, 5): Decimal(10)}


def test_a_failed_asset_is_not_asked_again_for_a_while() -> None:
    yahoo, seen = provider(lambda request: httpx.Response(500))

    first = yahoo.daily_closes({"ITSA4": (BRL, START, END)})
    second = yahoo.daily_closes({"ITSA4": (BRL, START, END)})

    assert first == second == {"ITSA4": None}
    assert len(seen) == 1


def test_several_splits_multiply_for_older_closes() -> None:
    body = history(
        [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 20)],
        [5, 10, 20],
        splits=[(date(2026, 1, 10), 2, 1), (date(2026, 1, 15), 2, 1)],
    )

    assert closes_of(body) == {
        date(2026, 1, 5): Decimal(20),
        date(2026, 1, 12): Decimal(20),
        date(2026, 1, 20): Decimal(20),
    }


def test_an_asset_cut_by_the_overall_deadline_is_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prazo estourado não é falha do ativo: não fica 15 minutos sem histórico."""
    import time  # noqa: PLC0415

    from carteira.adapters.market_data import yahoo as module  # noqa: PLC0415

    monkeypatch.setattr(module, "TOTAL_DEADLINE_SECONDS", 0.2)
    body = history([date(2026, 1, 5)], [10])
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            time.sleep(0.6)
        return httpx.Response(200, content=body)

    yahoo, seen = provider(handler)

    first = yahoo.daily_closes({"ITSA4": (BRL, START, END)})
    second = yahoo.daily_closes({"ITSA4": (BRL, START, END)})

    assert first == {"ITSA4": None}
    assert second == {"ITSA4": {date(2026, 1, 5): Decimal(10)}}
    assert len(seen) == 2


def test_the_ibovespa_symbol_is_asked_as_is_but_other_symbols_are_not() -> None:
    yahoo, seen = provider(lambda request: httpx.Response(200, content=history([], [])))

    result = yahoo.daily_closes({"^BVSP": (BRL, START, END), "^XYZ": (BRL, START, END)})

    assert set(result) == {"^BVSP"}
    [request] = seen
    assert request.url.raw_path.decode().startswith("/v8/finance/chart/%5EBVSP")


def crypto_closes(dollar: httpx.Response) -> dict[date, Decimal] | None:
    """BTC de quinta (2/jan/2025) a domingo, com o câmbio de `dollar`."""
    days = [date(2025, 1, day) for day in (2, 3, 4, 5)]

    def handler(request: httpx.Request) -> httpx.Response:
        if "BRL" in request.url.path:
            return dollar
        assert request.url.path.endswith("/BTC-USD")
        return httpx.Response(200, content=history(days, [100, 110, 120, 130], currency="USD"))

    yahoo, _ = provider(handler)
    return yahoo.daily_closes({"BTC": (BRL, date(2025, 1, 2), date(2025, 1, 31))})["BTC"]


def test_crypto_in_reais_uses_the_rate_of_the_day_or_the_last_one_before() -> None:
    rates = history([date(2024, 12, 31), date(2025, 1, 3)], [6, 5])

    assert crypto_closes(httpx.Response(200, content=rates)) == {
        date(2025, 1, 2): Decimal(600),  # o de 31/12
        date(2025, 1, 3): Decimal(550),
        date(2025, 1, 4): Decimal(600),  # sábado e domingo: o de sexta
        date(2025, 1, 5): Decimal(650),
    }


def test_crypto_without_a_recent_rate_is_not_invented() -> None:
    assert crypto_closes(httpx.Response(500)) is None  # falha: tenta de novo depois
    assert crypto_closes(httpx.Response(404)) is None
    stalled = history([date(2024, 12, 26)], [6])
    assert crypto_closes(httpx.Response(200, content=stalled)) is None


def test_a_late_rate_is_waited_for_and_a_hole_is_a_failure() -> None:
    """Auditoria: o que é gravado não se corrige, então dia útil sem câmbio não se chuta."""
    monday, tuesday = date(2026, 12, 14), date(2026, 12, 15)
    asset = {monday: Decimal(100), tuesday: Decimal(100)}
    late = {monday: Decimal(5)}

    assert _closes_in_reais(asset, late, date(2026, 12, 16)) == {monday: Decimal(500)}
    assert _closes_in_reais(asset, late, date(2026, 12, 18)) is None  # não é mais atraso
    # Feriado: já existe câmbio depois dele.
    holiday = {monday: Decimal(5), date(2026, 12, 16): Decimal(6)}
    assert _closes_in_reais(asset, holiday, date(2026, 12, 17)) == {
        monday: Decimal(500),
        tuesday: Decimal(500),
    }
    # Sábado com o câmbio de sexta ainda sem chegar não usa o de quinta.
    saturday, thursday = date(2026, 12, 12), date(2026, 12, 10)
    assert _closes_in_reais({saturday: Decimal(1)}, {thursday: Decimal(5)}, monday) is None


def test_the_rate_is_downloaded_once_for_all_cryptos() -> None:
    days = [date(2025, 1, 2), date(2025, 1, 3)]

    def handler(request: httpx.Request) -> httpx.Response:
        currency = "BRL" if "BRL" in request.url.path else "USD"
        return httpx.Response(200, content=history(days, [5, 5], currency=currency))

    yahoo, seen = provider(handler)
    period = (BRL, date(2025, 1, 2), date(2025, 1, 31))

    found = yahoo.daily_closes({"BTC": period, "ETH": period, "SOL": period})

    assert all(closes == {day: Decimal(25) for day in days} for closes in found.values())
    assert sum("BRL" in request.url.path for request in seen) == 1
