"""O pool de conexões cabe as travas das leituras pesadas e ainda sobra para o resto."""

from sqlalchemy.pool import QueuePool

from carteira.adapters.persistence.db import (
    LIGHT_REQUESTS_HEADROOM,
    POOL_TIMEOUT_SECONDS,
    make_engine,
)
from carteira.api import report_gate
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
