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


STATEMENT_TIMEOUT_MS = 15_000


def make_engine(url: URL | str) -> Engine:
    # hide_parameters: valores das queries nunca aparecem em mensagens de erro/log.
    # connect_timeout: banco parado falha em segundos, em vez de travar a requisição.
    return create_engine(
        url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            # Nenhuma consulta passa disso: um relatório lento não segura a conexão para sempre.
            "options": f"-c statement_timeout={STATEMENT_TIMEOUT_MS}",
        },
    )


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine, expire_on_commit=False)


@contextmanager
def transaction(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Uma unidade de trabalho: commit no fim, rollback em qualquer erro."""
    with factory() as session, session.begin():
        yield session
