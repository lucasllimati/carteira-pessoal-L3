"""Fixtures compartilhadas. Banco real (PostgreSQL via testcontainers) só para quem pede.

O contêiner sobe uma vez por sessão de testes e só se algum teste usar `database_url`;
as migrações do Alembic são aplicadas nele, e as tabelas são esvaziadas após cada teste.
"""

import base64
import contextlib
import os
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from carteira.adapters.persistence.db import make_engine, make_session_factory
from carteira.core.config import AppEnv, Settings

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
WEB_HEADERS = {"x-carteira-client": "web"}


def alembic_config(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = url
    return config


@pytest.fixture(scope="session")
def postgres_container() -> Iterator[PostgresContainer]:
    """O container do PostgreSQL de teste (o backup roda `pg_dump` dentro dele)."""
    container = None
    try:
        container = PostgresContainer("postgres:16-alpine", driver="psycopg")
        container.start()
    except Exception as exc:
        if container is not None:
            with contextlib.suppress(Exception):
                container.stop()  # criado mas não subiu: não deixa container órfão
        pytest.skip(f"PostgreSQL de teste indisponível (Docker?): {type(exc).__name__}")
    try:
        yield container
    finally:
        container.stop()


@pytest.fixture(scope="session")
def database_url(postgres_container: PostgresContainer) -> Iterator[str]:
    url = postgres_container.get_connection_url()
    previous = os.environ.get("CARTEIRA_DATABASE_URL")
    os.environ["CARTEIRA_DATABASE_URL"] = url
    try:
        command.upgrade(alembic_config(url), "head")
        yield url
    finally:
        if previous is None:
            os.environ.pop("CARTEIRA_DATABASE_URL", None)
        else:
            os.environ["CARTEIRA_DATABASE_URL"] = previous


@pytest.fixture
def migrations(database_url: str) -> Config:
    """Configuração do Alembic apontando para o banco de teste."""
    return alembic_config(database_url)


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    engine = make_engine(database_url)
    yield engine
    with engine.begin() as connection:
        connection.execute(
            text(
                "TRUNCATE users, sessions, imports, trades, index_rates, price_history, "
                "price_coverage CASCADE"
            )
        )
    engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return make_session_factory(engine)


def make_settings(env: AppEnv = AppEnv.LOCAL) -> Settings:
    return Settings(
        _env_file=None,
        app_env=env,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="db-password",
        allow_registration=True,
    )


@pytest.fixture
def api(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    """Cliente HTTP da API ligado ao banco de teste."""
    from carteira.api.deps import get_rate_provider, get_session_factory  # noqa: PLC0415
    from carteira.api.main import create_app  # noqa: PLC0415

    app = create_app(make_settings())
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    # Sem rede nos testes: CDI falso, 0,04% em todo dia de semana.
    app.dependency_overrides[get_rate_provider] = fake_cdi
    with TestClient(app) as client:
        yield client


def fake_cdi() -> "FakeCdi":
    """Dependência sem parâmetros (o FastAPI leria os do construtor como query)."""
    return FakeCdi()


class FakeCdi:
    def __init__(self, rate: str = "0.04") -> None:
        self.rate = Decimal(rate)
        self.asked: list[tuple[date, date]] = []

    def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]:
        self.asked.append((start, end))
        days = (end - start).days + 1
        every = (start + timedelta(days=i) for i in range(days))
        return {day: self.rate for day in every if day.weekday() < 5}


# Rotas que conferem o código da verificação em duas etapas com `datetime.now(UTC)`.
_CLOCK_ROUTES = (
    "carteira.api.routes.two_factor",
    "carteira.api.routes.auth",
    "carteira.api.routes.account",
)


def freeze_route_clock(monkeypatch: pytest.MonkeyPatch) -> datetime:
    """Congela o "agora" dessas rotas no meio do passo de 30 s do TOTP, longe da virada.

    Sem isso, um código gerado no teste pode cair do lado errado da virada do passo
    entre gerar e o servidor conferir (o teste falhava de vez em quando no CI). Devolve
    o instante, para o teste gerar os códigos com ele.
    """
    real = datetime.now(UTC).replace(microsecond=0)
    frozen = real - timedelta(seconds=real.timestamp() % 30) + timedelta(seconds=15)

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz: object = None) -> "_Frozen":  # type: ignore[override]
            moment = frozen if tz is not None else frozen.replace(tzinfo=None)
            return cls.fromtimestamp(moment.timestamp(), tz=moment.tzinfo)

    for module in _CLOCK_ROUTES:
        monkeypatch.setattr(f"{module}.datetime", _Frozen)
    return frozen
