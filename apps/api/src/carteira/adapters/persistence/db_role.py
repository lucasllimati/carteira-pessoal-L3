"""Papel de execução da API no PostgreSQL (R5): lê e grava linhas, e nada além disso.

O dono do banco segue nas migrações e nos comandos do administrador. Se alguém conseguir
rodar SQL pela API, este papel não cria nem apaga tabelas, não lê arquivos do servidor e não
muda a versão das migrações. Rodar de novo é seguro: atualiza a senha e as permissões.
"""

from typing import LiteralString

from psycopg import Connection, sql
from sqlalchemy import Engine

_ATTRIBUTES = sql.SQL(
    "LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT"
)

_PERMISSIONS: tuple[LiteralString, ...] = (
    "REVOKE CREATE ON SCHEMA public FROM PUBLIC",
    "REVOKE ALL ON DATABASE {database} FROM {role}",
    "GRANT CONNECT ON DATABASE {database} TO {role}",
    "REVOKE ALL ON SCHEMA public FROM {role}",
    "GRANT USAGE ON SCHEMA public TO {role}",
    "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {role}",
    "GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}",
    "REVOKE INSERT, UPDATE, DELETE ON alembic_version FROM {role}",
    # Tabelas das próximas migrações já nascem com a mesma permissão.
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
    "GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {role}",
    "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {role}",
)


def ensure_app_role(engine: Engine, *, role: str, password: str) -> None:
    raw = engine.raw_connection()
    try:
        connection = raw.driver_connection
        if not isinstance(connection, Connection):  # pragma: no cover - o projeto só usa psycopg
            raise TypeError("db-role precisa do psycopg")
        _grant(connection, role, password)
        connection.commit()
    finally:
        raw.close()


def _grant(connection: Connection[tuple[object, ...]], role: str, password: str) -> None:
    name = sql.Identifier(role)
    found = connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
    # Já embaralhada: a senha em claro não chega ao servidor nem ao registro dele.
    sealed = connection.pgconn.encrypt_password(
        password.encode(), role.encode(), b"scram-sha-256"
    ).decode()
    connection.execute(
        sql.SQL("{} ROLE {} {} PASSWORD {}").format(
            sql.SQL("ALTER" if found else "CREATE"), name, _ATTRIBUTES, sql.Literal(sealed)
        )
    )
    database = sql.Identifier(connection.info.dbname)
    for statement in _PERMISSIONS:
        connection.execute(sql.SQL(statement).format(role=name, database=database))
