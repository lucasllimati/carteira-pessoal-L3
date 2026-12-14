"""O pool de conexões cabe as travas das leituras pesadas e ainda sobra para o resto; o
cache de cotações grava por um pool à parte."""

from sqlalchemy.pool import QueuePool

from carteira.adapters.persistence.db import (
    LIGHT_REQUESTS_HEADROOM,
    POOL_TIMEOUT_SECONDS,
    PRICE_WRITER_POOL_SIZE,
    make_engine,
    make_session_factory,
)
from carteira.api import report_gate
from carteira.api.deps import price_cache_writer
from carteira.api.report_gate import ReportGate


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
