"""Telemetria em memória da Administração (ADR 0050)."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from carteira.adapters.watched_http import WatchedTransport
from carteira.api.middleware import TelemetryMiddleware
from carteira.core.telemetry import UNKNOWN_ROUTE, Telemetry

NOW = datetime(2026, 12, 28, 12, 30, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now


def test_counts_by_route_with_percentiles_and_refusals() -> None:
    seen = Telemetry(Clock())
    for ms in range(1, 101):
        seen.request("GET", "/trades", 200, ms)
    seen.request("GET", "/trades", 404, 5)
    [route] = seen.snapshot().routes
    assert (route.count, route.refused, route.failed, route.slowest_ms) == (101, 1, 0, 100)
    assert 94 <= route.percentile(0.95) <= 97


def test_only_the_last_24_hours_and_50_errors_stay() -> None:
    clock = Clock()
    seen = Telemetry(clock)
    seen.request("GET", "/a", 500, 1, "ValueError")
    clock.now += timedelta(hours=24)
    for _ in range(60):
        seen.request("GET", "/b", 503, 1)
    shot = seen.snapshot()
    assert len(shot.hours) == 24
    assert sum(h.count for h in shot.hours) == shot.hours[-1].failed == 60
    assert len(shot.errors) == 50


def test_a_job_keeps_the_type_of_the_failure_and_never_the_message() -> None:
    seen = Telemetry(Clock())
    seen.job_known("cleanup", 60)

    def broken() -> None:
        raise ValueError("CPF 123")

    with pytest.raises(ValueError, match="CPF"):
        seen.run_job("cleanup", broken)
    [job] = seen.snapshot().jobs
    assert (job.failed_with, job.running) == ("ValueError", False)
    seen.run_job("cleanup", lambda: None)
    assert seen.snapshot().jobs[0].failed_with is None


def test_the_api_records_the_template_and_never_what_was_asked() -> None:
    seen = Telemetry()
    app = FastAPI()

    @app.get("/assets/{ticker}")
    def asset(ticker: str) -> str:
        if ticker == "BOOM":
            raise RuntimeError("segredo-da-pessoa")
        return ticker

    @app.get("/health")
    def health() -> str:
        return "ok"

    app.add_middleware(TelemetryMiddleware, telemetry=seen)
    api = TestClient(app, raise_server_exceptions=False)
    api.get("/assets/PETR4?q=segredo-da-pessoa")
    api.get("/assets/BOOM")
    api.get("/segredo-da-pessoa")
    api.get("/health")

    shot = seen.snapshot()
    assert {r.route: r.count for r in shot.routes} == {"/assets/{ticker}": 2, UNKNOWN_ROUTE: 1}
    assert [(e.route, e.status, e.kind) for e in shot.errors] == [
        ("/assets/{ticker}", 500, "RuntimeError")
    ]
    assert "segredo" not in repr(shot)
    assert "PETR4" not in repr(shot)


def test_knocking_on_the_door_a_refusal_still_means_it_is_up() -> None:
    def refuse(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(403)

    for knocking, expected in ((True, (1, 0)), (False, (0, 1))):
        seen = Telemetry()
        transport = WatchedTransport(httpx.MockTransport(refuse), telemetry=seen, knocking=knocking)
        with httpx.Client(transport=transport) as client:
            client.get("https://fonte.example/")
        [source] = seen.snapshot().sources
        assert (source.ok, source.failed) == expected


def test_a_source_is_known_by_the_host_only() -> None:
    seen = Telemetry()

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/lenta":
            raise httpx.ReadTimeout("PETR4")
        return httpx.Response({"/fora": 503, "/nada": 404}.get(request.url.path, 200))

    transport = WatchedTransport(httpx.MockTransport(answer), telemetry=seen)
    with httpx.Client(transport=transport) as client:
        client.get("https://fonte.example/PETR4?x=1")
        client.get("https://fonte.example/nada")
        client.get("https://fonte.example/fora")
        with pytest.raises(httpx.ReadTimeout):
            client.get("https://fonte.example/lenta")
    [source] = seen.snapshot().sources
    assert (source.host, source.ok, source.failed) == ("fonte.example", 2, 2)
    assert source.last_failure == "ReadTimeout"
    assert "PETR4" not in repr(source)
