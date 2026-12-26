"""CDI do Banco Central com transporte HTTP simulado (sem rede)."""

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal

import httpx
import pytest

from carteira.adapters.market_data import bcb
from carteira.adapters.market_data.bcb import (
    BcbCdiProvider,
    BcbIpcaProvider,
    BcbPtaxBuyProvider,
    BcbPtaxProvider,
    BcbSelicProvider,
)
from carteira.domain.calendar import YearMonth


def provider(handler: object) -> tuple[BcbCdiProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)  # type: ignore[operator, no-any-return]

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    return BcbCdiProvider(client), seen


def ok(items: list[dict[str, str]]) -> httpx.Response:
    return httpx.Response(200, content=json.dumps(items).encode())


def test_reads_the_daily_rates_and_sends_only_series_and_dates() -> None:
    cdi, seen = provider(
        lambda _: ok(
            [{"data": "05/01/2026", "valor": "0.050788"}, {"data": "06/01/2026", "valor": "0,05"}]
        )
    )

    rates = cdi.daily_cdi(date(2026, 1, 5), date(2026, 1, 9))

    assert rates == {date(2026, 1, 5): Decimal("0.050788"), date(2026, 1, 6): Decimal("0.05")}
    [request] = seen
    assert request.url.path == "/dados/serie/bcdata.sgs.12/dados"
    assert dict(request.url.params) == {
        "formato": "json",
        "dataInicial": "05/01/2026",
        "dataFinal": "09/01/2026",
    }
    assert "cookie" not in request.headers


def test_long_ranges_are_split_in_chunks() -> None:
    cdi, seen = provider(lambda _: ok([]))

    cdi.daily_cdi(date(2015, 1, 1), date(2026, 1, 1))

    assert len(seen) == 3


def test_hostile_or_broken_answers_become_no_data() -> None:
    answers = [
        httpx.Response(500),
        httpx.Response(200, content=b"<html>"),
        ok([{"data": "05/01/2030", "valor": "0.05"}]),  # fora do intervalo pedido
        ok([{"data": "05/01/2026", "valor": "7"}]),  # 7% ao dia
        ok([{"data": "05/01/2026", "valor": "NaN"}]),
        httpx.Response(200, content=b"[" + b'{"data":"05/01/2026","valor":"0.05"},' * 20_000),
        httpx.Response(200, content=b'{"erro": "x"}'),
    ]
    for answer in answers:
        cdi, _ = provider(lambda _, response=answer: response)

        assert cdi.daily_cdi(date(2026, 1, 5), date(2026, 1, 9)) == {}


def test_the_same_range_is_not_asked_again_right_away() -> None:
    cdi, seen = provider(lambda _: ok([{"data": "05/01/2026", "valor": "0.05"}]))

    cdi.daily_cdi(date(2026, 1, 5), date(2026, 1, 9))
    cdi.daily_cdi(date(2026, 1, 5), date(2026, 1, 9))

    assert len(seen) == 1


def test_network_failure_is_no_data() -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline")

    cdi, _ = provider(fail)

    assert cdi.daily_cdi(date(2026, 1, 5), date(2026, 1, 9)) == {}


def test_selic_reads_its_own_series() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok([{"data": "05/01/2026", "valor": "0.050788"}])

    selic = BcbSelicProvider(httpx.Client(transport=httpx.MockTransport(handler)))

    rates = selic.daily_selic(date(2026, 1, 5), date(2026, 1, 9))

    assert rates == {date(2026, 1, 5): Decimal("0.050788")}
    assert [request.url.path for request in seen] == ["/dados/serie/bcdata.sgs.11/dados"]


def ipca_provider(handler: object) -> tuple[BcbIpcaProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)  # type: ignore[operator, no-any-return]

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    return BcbIpcaProvider(client), seen


def test_ipca_reads_the_monthly_change_by_month_and_accepts_deflation() -> None:
    ipca, seen = ipca_provider(
        lambda _: ok(
            [{"data": "01/01/2026", "valor": "0.42"}, {"data": "01/02/2026", "valor": "-0.12"}]
        )
    )

    rates = ipca.monthly_ipca(date(2026, 1, 1), date(2026, 3, 31))

    assert rates == {YearMonth(2026, 1): Decimal("0.42"), YearMonth(2026, 2): Decimal("-0.12")}
    [request] = seen
    assert request.url.path == "/dados/serie/bcdata.sgs.433/dados"


def test_ipca_out_of_range_is_no_data() -> None:
    ipca, _ = ipca_provider(lambda _: ok([{"data": "01/01/2026", "valor": "42"}]))

    assert ipca.monthly_ipca(date(2026, 1, 1), date(2026, 3, 31)) == {}


def test_a_long_range_stops_at_the_total_deadline_without_remembering_the_rest() -> None:
    seen: list[httpx.Request] = []
    ticks = iter(range(0, 10_000, 7))  # cada consulta ao relógio avança 7 s

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok([])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    cdi = BcbCdiProvider(client, clock=lambda: float(next(ticks)))

    cdi.daily_cdi(date(2000, 1, 3), date(2026, 1, 9))

    assert 0 < len(seen) < 6  # 26 anos seriam 6 blocos


def test_the_most_recent_chunk_is_asked_first(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bcb, "_POOL", ThreadPoolExecutor(max_workers=1))
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok([])

    cdi = BcbCdiProvider(httpx.Client(transport=httpx.MockTransport(handler)))

    cdi.daily_cdi(date(2010, 1, 4), date(2026, 1, 9))

    assert seen[0].url.params["dataFinal"] == "09/01/2026"


def test_chunks_are_asked_at_the_same_time() -> None:
    together = threading.Barrier(3, timeout=5)  # só abre com os 3 pedidos em andamento

    def handler(request: httpx.Request) -> httpx.Response:
        together.wait()
        start = request.url.params["dataInicial"]
        return ok([{"data": start, "valor": "0.05"}])

    cdi = BcbCdiProvider(httpx.Client(transport=httpx.MockTransport(handler)))

    assert len(cdi.daily_cdi(date(2015, 1, 1), date(2026, 1, 1))) == 3


def test_ipca_dated_on_the_first_of_the_month_of_a_mid_month_start_is_kept() -> None:
    """O SGS data o IPCA no dia 1º: pedir a partir de 30/11 traz o de 01/11."""
    ipca, _ = ipca_provider(
        lambda _: ok(
            [{"data": "01/11/2021", "valor": "0.95"}, {"data": "01/12/2021", "valor": "0.73"}]
        )
    )

    rates = ipca.monthly_ipca(date(2021, 11, 30), date(2021, 12, 31))

    assert rates == {YearMonth(2021, 11): Decimal("0.95"), YearMonth(2021, 12): Decimal("0.73")}


def ptax_provider(handler: object) -> tuple[BcbPtaxProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)  # type: ignore[operator, no-any-return]

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    return BcbPtaxProvider(client), seen


def test_ptax_reads_the_dollar_sell_rate_of_series_1() -> None:
    ptax, seen = ptax_provider(lambda _: ok([{"data": "03/12/2026", "valor": "5.4321"}]))

    rates = ptax.usd_sell(date(2026, 11, 20), date(2026, 12, 4))

    assert rates == {date(2026, 12, 3): Decimal("5.4321")}
    assert seen[0].url.path == "/dados/serie/bcdata.sgs.1/dados"


def test_ptax_out_of_range_is_no_data() -> None:
    ptax, _ = ptax_provider(lambda _: ok([{"data": "03/12/2026", "valor": "0"}]))

    assert ptax.usd_sell(date(2026, 11, 20), date(2026, 12, 4)) == {}


def test_a_failure_is_asked_again_much_sooner_than_good_data() -> None:
    now = [0.0]
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(500) if len(seen) == 1 else ok([{"data": "03/12/2026", "valor": "5"}])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ptax = BcbPtaxProvider(client, clock=lambda: now[0])
    window = (date(2026, 11, 20), date(2026, 12, 4))

    assert ptax.usd_sell(*window) == {}
    now[0] = 60.0
    assert ptax.usd_sell(*window) == {}
    now[0] = 11 * 60.0
    assert ptax.usd_sell(*window) == {date(2026, 12, 3): Decimal(5)}
    now[0] = 60 * 60.0
    ptax.usd_sell(*window)
    assert len(seen) == 2


def test_ptax_buy_reads_the_dollar_buy_rate_of_series_10813() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok([{"data": "02/01/2025", "valor": "6.2080"}])

    client = httpx.Client(transport=httpx.MockTransport(handler))
    rates = BcbPtaxBuyProvider(client).usd_buy(date(2024, 12, 20), date(2025, 1, 3))

    assert rates == {date(2025, 1, 2): Decimal("6.2080")}
    assert seen[0].url.path == "/dados/serie/bcdata.sgs.10813/dados"
