"""Ambiente do Alembic: usa os modelos do projeto e a URL das configurações."""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL

from carteira.adapters.persistence import models  # noqa: F401 - registra as tabelas
from carteira.adapters.persistence.db import Base, database_url, make_engine
from carteira.core.config import get_settings

config = context.config
if config.config_file_name is not None:
    # Não desligar loggers já configurados pela app (ex.: uvicorn com redação de PII).
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> URL | str:
    # Ordem: URL passada por código (testes) > variável de ambiente > .env do projeto.
    explicit = config.attributes.get("database_url")
    return explicit or os.environ.get("CARTEIRA_DATABASE_URL") or database_url(get_settings())


def run_migrations_offline() -> None:
    context.configure(url=_url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = make_engine(_url())
    try:
        with connectable.connect() as connection:
            # A app limita cada consulta a 15 s; uma migração (índice, backfill) pode demorar.
            connection.exec_driver_sql("SET statement_timeout = 0")
            connection.commit()
            context.configure(connection=connection, target_metadata=target_metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        # Também quando a migração recusa (ex.: downgrade que juntaria carteiras).
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
