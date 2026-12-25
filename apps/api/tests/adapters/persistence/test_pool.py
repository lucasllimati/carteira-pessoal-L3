"""O pool de conexões cabe as travas das leituras pesadas e ainda sobra para o resto; o
cache de cotações grava por um pool à parte."""

import logging
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.pool import QueuePool

from carteira.adapters.persistence.db import (
    LIGHT_REQUESTS_HEADROOM,
    POOL_TIMEOUT_SECONDS,
    PRICE_WRITER_POOL_SIZE,
    make_engine,
    make_session_factory,
)
from carteira.api import report_gate
from carteira.api.deps import _session_writer, _touch_if_stale, price_cache_writer
from carteira.api.main import create_app
from carteira.api.report_gate import ReportGate
from carteira.application.auth import OpenSession
from carteira.core.config import Settings


def test_the_pool_fits_every_heavy_gate_plus_room_for_light_requests() -> None:
    gates = {id(v): v for v in vars(report_gate).values() if isinstance(v, ReportGate)}
    heavy = sum(gate.total for gate in gates.values())
    pool = make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db").pool

    assert isinstance(pool, QueuePool)
    assert pool.size() + pool._max_overflow >= heavy + LIGHT_REQUESTS_HEADROOM


def test_waiting_for_a_connection_fails_fast() -> None:
    pool = make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db").pool

    assert isinstance(pool, QueuePool)
    assert pool.timeout() == POOL_TIMEOUT_SECONDS <= 10


def test_price_cache_writes_use_their_own_small_pool_on_the_same_database() -> None:
    main = make_session_factory(make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db"))

    writer = price_cache_writer(main)

    engine = writer.kw["bind"]
    assert engine is not main.kw["bind"]
    assert engine.url == main.kw["bind"].url
    assert isinstance(engine.pool, QueuePool)
    assert engine.pool.size() == PRICE_WRITER_POOL_SIZE
    assert price_cache_writer(main) is writer


def test_session_use_is_written_outside_the_main_pool_without_a_long_wait() -> None:
    main = make_session_factory(make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db"))

    engine = _session_writer(main.kw["bind"].url).kw["bind"]

    assert engine is not main.kw["bind"]
    assert engine.pool.timeout() <= 1


def test_failing_to_write_the_session_use_does_not_deny_the_request(
    caplog: pytest.LogCaptureFixture,
) -> None:
    unreachable = make_session_factory(make_engine("postgresql+psycopg://u:p@127.0.0.1:1/db"))
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)
    old = now - timedelta(days=1)

    with caplog.at_level(logging.WARNING):
        _touch_if_stale(unreachable, "token-sintetico", OpenSession(uuid.uuid4(), old, old), now)

    assert "session touch failed" in caplog.text
    assert "token-sintetico" not in caplog.text


def test_no_free_connection_is_a_503_and_not_a_500() -> None:
    app = create_app(Settings(_env_file=None))

    @app.get("/busy")
    def busy() -> None:
        raise PoolTimeoutError

    response = TestClient(app).get("/busy")

    assert response.status_code == 503
    assert "Aguarde" in response.json()["detail"]
