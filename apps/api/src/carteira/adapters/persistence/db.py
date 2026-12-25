"""Engine e sessões do SQLAlchemy a partir das configurações."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import URL, Engine, MetaData, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from carteira.core.config import Settings

# Nomes previsíveis para índices e constraints (regra sql.md), usados pelo Alembic.
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s__%(column_0_N_name)s",
    "uq": "uq_%(table_name)s__%(column_0_N_name)s",
    "ck": "ck_%(table_name)s__%(constraint_name)s",
    "fk": "fk_%(table_name)s__%(column_0_name)s__%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


CONNECT_TIMEOUT_SECONDS = 5


def database_url(settings: Settings) -> URL:
    """O dono do banco: migrações e comandos do administrador."""
    # "localhost" pode tentar IPv6 (::1) primeiro e ficar pendurado: o PostgreSQL do
    # docker-compose só escuta em 127.0.0.1. Para conexão local, usamos o IPv4 direto.
    host = "127.0.0.1" if settings.postgres_host == "localhost" else settings.postgres_host
    return URL.create(
        "postgresql+psycopg",
        username=settings.postgres_user,
        password=settings.postgres_password.get_secret_value(),
        host=host,
        port=settings.postgres_port,
        database=settings.postgres_db,
    )


def runtime_database_url(settings: Settings) -> URL:
    """O que a API usa: o papel de execução, se configurado (R5); senão, o dono."""
    url = database_url(settings)
    if not settings.postgres_app_user:
        return url
    return url.set(
        username=settings.postgres_app_user,
        password=settings.postgres_app_password.get_secret_value(),
    )


STATEMENT_TIMEOUT_MS = 15_000
# Transação aberta e parada (esperando o Yahoo, pedido travado): o servidor a encerra.
# Folgado acima do prazo total dos provedores, que fica em segundos.
IDLE_IN_TRANSACTION_TIMEOUT_MS = 60_000
# Pool (DE-1): as travas das leituras pesadas (`report_gate`, 17 x 2 hoje) mais folga para
# os pedidos leves. O padrão do SQLAlchemy (5 + 10) era menor que só as travas.
POOL_SIZE = 10
POOL_MAX_OVERFLOW = 34
LIGHT_REQUESTS_HEADROOM = 10
# Sem conexão livre, falha em segundos (503) em vez de segurar o pedido 30 s.
POOL_TIMEOUT_SECONDS = 10
# Gravação do cache público de cotações (DE-4): pool próprio e pequeno, para o pedido que
# já segura uma conexão do pool principal nunca esperar por outra dele.
PRICE_WRITER_POOL_SIZE = 2
PRICE_WRITER_MAX_OVERFLOW = 2
# Anotar o uso da sessão (ADR 0032): mesmo motivo, e sem esperar quando o pool está cheio.
SESSION_WRITER_POOL_SIZE = 1
SESSION_WRITER_MAX_OVERFLOW = 1
SESSION_WRITER_TIMEOUT_SECONDS = 1


def make_engine(
    url: URL | str,
    *,
    pool_size: int = POOL_SIZE,
    max_overflow: int = POOL_MAX_OVERFLOW,
    pool_timeout: float = POOL_TIMEOUT_SECONDS,
) -> Engine:
    # hide_parameters: valores das queries nunca aparecem em mensagens de erro/log.
    # connect_timeout: banco parado falha em segundos, em vez de travar a requisição.
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            # Nenhuma consulta passa disso: um relatório lento não segura a conexão para sempre.
            "options": (
                f"-c statement_timeout={STATEMENT_TIMEOUT_MS} "
                f"-c idle_in_transaction_session_timeout={IDLE_IN_TRANSACTION_TIMEOUT_MS}"
            ),
        },
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def transaction(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Uma unidade de trabalho: commit no fim, rollback em qualquer erro."""
    with factory() as session, session.begin():
        yield session
