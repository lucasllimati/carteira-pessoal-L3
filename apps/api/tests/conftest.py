"""Fixtures compartilhadas. Banco real (PostgreSQL via testcontainers) só para quem pede.

O contêiner sobe uma vez por sessão de testes e só se algum teste usar `database_url`;
as migrações do Alembic são aplicadas nele, e as tabelas são esvaziadas após cada teste.
"""

import base64
import contextlib
import os
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session, sessionmaker
from testcontainers.community.postgres import PostgresContainer

from carteira.adapters.persistence.db import make_engine, make_session_factory
from carteira.core import security
from carteira.core.config import AppEnv, Settings
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.fixed_income import TreasuryBond, TreasuryKey, TreasuryPrice

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
WEB_HEADERS = {"x-carteira-client": "web"}


def alembic_config(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["database_url"] = url
    return config


# Peso de um teste na divisão entre máquinas da CI: quem usa o banco custa bem mais.
_DB_TEST_WEIGHT = 20


def shard_files(weights: dict[str, int], total: int) -> list[set[str]]:
    """Reparte os arquivos de teste em `total` grupos de peso parecido.

    Guloso e determinístico: do arquivo mais pesado ao mais leve (empate pelo nome), cada um
    vai para o grupo mais leve no momento (empate pelo índice). Arquivo inteiro num grupo só,
    para as fixtures de módulo não subirem duas vezes.
    """
    groups: list[set[str]] = [set() for _ in range(total)]
    loads = [0] * total
    for name in sorted(weights, key=lambda one: (-weights[one], one)):
        lightest = min(range(total), key=lambda index: (loads[index], index))
        groups[lightest].add(name)
        loads[lightest] += weights[name]
    return groups


def parse_shard(value: str) -> tuple[int, int]:
    """`"2/4"` -> (2, 4). Recusa formato ou faixa inválidos (a CI erraria em silêncio)."""
    index, _, total = value.partition("/")
    if not (index.isdigit() and total.isdigit()) or not 1 <= int(index) <= int(total):
        raise pytest.UsageError(f"PYTEST_SHARD inválido: {value!r} (use N/TOTAL, ex.: 2/4)")
    return int(index), int(total)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Com `PYTEST_SHARD=N/TOTAL`, roda só a N-ésima parte da suíte (a CI usa 4 máquinas).

    Sem a variável, roda tudo. A divisão é por arquivo, pesando quem usa o banco.
    """
    value = os.environ.get("PYTEST_SHARD")
    if not value:
        return
    index, total = parse_shard(value)
    weights: dict[str, int] = {}
    for item in items:
        cost = _DB_TEST_WEIGHT if "database_url" in getattr(item, "fixturenames", ()) else 1
        weights[item.path.as_posix()] = weights.get(item.path.as_posix(), 0) + cost
    mine = shard_files(weights, total)[index - 1]
    kept = [item for item in items if item.path.as_posix() in mine]
    dropped = [item for item in items if item.path.as_posix() not in mine]
    if dropped:
        config.hook.pytest_deselected(items=dropped)
    items[:] = kept


_PRODUCTION_HASHER = security._hasher
_CHEAP_HASHER = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)


@pytest.fixture(autouse=True, scope="session")
def _cheap_password_hashing() -> Iterator[None]:
    """Argon2id no custo mínimo durante os testes.

    O de produção (64 MiB, 3 passadas) é lento de propósito; com um cadastro por teste de
    API, tomava boa parte da suíte. A produção não muda, e `real_password_hashing` devolve
    o hasher de verdade ao teste que confere os parâmetros.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(security, "_hasher", _CHEAP_HASHER)
        yield


@pytest.fixture
def real_password_hashing(monkeypatch: pytest.MonkeyPatch) -> None:
    """O hasher de produção, para o teste que confere os parâmetros."""
    monkeypatch.setattr(security, "_hasher", _PRODUCTION_HASHER)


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
                "price_coverage, key_checks CASCADE"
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
        # Sem a limpeza periódica: os testes controlam o que vence e quando.
        auth_cleanup_interval_minutes=0,
    )


def make_pdf(pages: Sequence[str], *, size: tuple[int, int] = (700, 900)) -> bytes:
    """PDF mínimo (Courier, uma linha de texto por linha), para as notas inventadas."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>",
    ]
    kids: list[int] = []
    for page in pages:
        shown = []
        for index, line in enumerate(page.splitlines()):
            if line.strip():
                escaped = line.encode("cp1252").replace(b"\\", b"\\\\")
                escaped = escaped.replace(b"(", b"\\(").replace(b")", b"\\)")
                top = size[1] - 20 - index * 10
                shown.append(b"BT /F1 7 Tf 20 %d Td (%s) Tj ET" % (top, escaped))
        stream = b"\n".join(shown)
        kids.append(len(objects) + 1)
        objects.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>"
            % (size[0], size[1], len(objects) + 2)
        )
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
    listed = b" ".join(b"%d 0 R" % number for number in kids)
    objects[1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), listed)
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    table = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\n" % (len(objects) + 1)
    out += b"startxref\n%d\n%%%%EOF\n" % table
    return bytes(out)


@pytest.fixture
def note_pdf() -> Callable[..., bytes]:
    return make_pdf


@pytest.fixture
def api(session_factory: sessionmaker[Session]) -> Iterator[TestClient]:
    """Cliente HTTP da API ligado ao banco de teste."""
    from carteira.api.deps import (  # noqa: PLC0415
        get_inflation_provider,
        get_rate_provider,
        get_selic_provider,
        get_session_factory,
        get_treasury_provider,
    )
    from carteira.api.main import create_app  # noqa: PLC0415

    app = create_app(make_settings())
    app.dependency_overrides[get_session_factory] = lambda: session_factory
    # Sem rede nos testes: CDI falso, 0,04% em todo dia de semana, e Selic falsa, 0,05%;
    # IPCA falso, 0,4% em todo mês; Tesouro falso (só o Prefixado 2029, ADR 0020).
    app.dependency_overrides[get_rate_provider] = fake_cdi
    app.dependency_overrides[get_selic_provider] = FakeSelic
    app.dependency_overrides[get_inflation_provider] = FakeIpca
    app.dependency_overrides[get_treasury_provider] = FakeTreasury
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


class FakeSelic:
    def daily_selic(self, start: date, end: date) -> dict[date, Decimal]:
        return FakeCdi("0.05").daily_cdi(start, end)


class FakeIpca:
    def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]:
        months = month_range(YearMonth.from_date(start), YearMonth.from_date(end).previous())
        return dict.fromkeys(months, Decimal("0.4"))


class FakeTreasury:
    def __init__(self) -> None:
        self.calls = 0

    def prices(self) -> dict[TreasuryKey, TreasuryPrice]:
        self.calls += 1
        bond, maturity = TreasuryBond.PREFIXED, date(2029, 1, 1)
        price = TreasuryPrice(bond, maturity, date(2026, 11, 13), Decimal("763.32"), Decimal(14))
        ipca = TreasuryPrice(
            TreasuryBond.IPCA,
            date(2035, 5, 15),
            date(2026, 11, 13),
            Decimal("2400.00"),
            Decimal("7.33"),
            Decimal("2420.00"),
            Decimal("7.21"),
        )
        return {(bond, maturity): price, (ipca.bond, ipca.maturity): ipca}

    def history(self, key: TreasuryKey) -> list[tuple[date, Decimal]]:
        if key != (TreasuryBond.PREFIXED, date(2029, 1, 1)):
            return []
        return [
            (date(2025, 10, 31), Decimal("690.00")),
            (date(2026, 9, 30), Decimal("750.00")),
            (date(2026, 10, 30), Decimal("760.00")),
            (date(2026, 11, 13), Decimal("763.32")),
        ]

    def rate_history(self, key: TreasuryKey) -> list[tuple[date, Decimal]]:
        if key != (TreasuryBond.IPCA, date(2035, 5, 15)):
            return []
        return [
            (date(2025, 11, 28), Decimal("6.90")),
            (date(2026, 10, 30), Decimal("7.40")),
            (date(2026, 11, 13), Decimal("7.21")),
        ]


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
