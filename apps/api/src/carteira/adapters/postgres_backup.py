"""Dump, gravação, retenção e conferência dos backups (I/O; as regras ficam em core/backup).

O `pg_dump` e o `pg_restore` rodam **dentro** do container do PostgreSQL
(`docker exec`): a máquina não precisa ter o PostgreSQL instalado. Nenhum comando passa
por shell, e as mensagens de erro não repetem a saída do banco (que pode ter dados).
"""

import logging
import subprocess
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from carteira.core.backup import BackupError, backup_name, encrypt, retained, stamp_of

logger = logging.getLogger(__name__)

CHECK_DATABASE = "carteira_restore_check"
# Tabelas contadas na conferência (o resto vem junto no dump; estas mostram se há dado).
CHECKED_TABLES = (
    "users",
    "portfolios",
    "trades",
    "income_events",
    "holdings",
    "audit_events",
)
# Consulta fixa (mesma ordem de CHECKED_TABLES) e a versão da migração no fim.
_COUNT_QUERY = (
    "SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM portfolios), "
    "(SELECT count(*) FROM trades), (SELECT count(*) FROM income_events), "
    "(SELECT count(*) FROM holdings), (SELECT count(*) FROM audit_events), "
    "(SELECT version_num FROM alembic_version)"
)
_TIMEOUT_SECONDS = 600


@dataclass(frozen=True, slots=True)
class RestoreCheck:
    counts: dict[str, int]
    migration: str


def _run(args: list[str], *, data: bytes | None = None, what: str) -> bytes:
    try:
        done = subprocess.run(  # noqa: S603 - lista fixa de argumentos, sem shell
            args, input=data, capture_output=True, check=False, timeout=_TIMEOUT_SECONDS
        )
    except FileNotFoundError:
        raise BackupError("O comando docker não foi encontrado. O Docker está instalado?") from None
    except subprocess.TimeoutExpired:
        raise BackupError(f"{what} demorou demais e foi interrompido.") from None
    if done.returncode != 0:
        logger.warning("backup step failed step=%s code=%s", what, done.returncode)
        raise BackupError(f"{what} falhou (código {done.returncode}). Veja se o banco está no ar.")
    return done.stdout


def compose_container(service: str = "db") -> str:
    """O container do serviço do `docker compose` (o banco do projeto)."""
    found = _run(["docker", "compose", "ps", "-q", service], what="Achar o container do banco")
    container = found.decode().strip().splitlines()
    if not container:
        raise BackupError(
            "O container do banco não está rodando. Suba com: docker compose up -d db"
        )
    return container[0]


def dump(container: str, *, user: str, database: str) -> bytes:
    """`pg_dump --format=custom` (comprimido), sem dono nem permissões no arquivo."""
    data = _run(
        [
            "docker", "exec", container, "pg_dump", "--format=custom", "--no-owner",
            "--no-privileges", "--username", user, database,
        ],
        what="O pg_dump",
    )  # fmt: skip
    if not data.startswith(b"PGDMP"):
        raise BackupError("O pg_dump não devolveu um dump válido.")
    return data


def write(folder: Path, data: bytes, *, recipient: str, now: datetime) -> Path:
    """Cifra e grava `carteira-<instante>.dump.age`, primeiro num temporário e depois
    renomeado: nunca fica meio arquivo com o nome de backup."""
    folder.mkdir(parents=True, exist_ok=True)
    sealed = encrypt(data, recipient)
    target = folder / backup_name(now)
    partial = target.with_name(target.name + ".parcial")
    partial.write_bytes(sealed)
    partial.replace(target)
    return target


def prune(folder: Path) -> list[Path]:
    """Apaga os backups fora da retenção (7/4/12). Outros arquivos nunca são tocados."""
    backups = {stamp: path for path in folder.iterdir() if (stamp := stamp_of(path.name))}
    keep = retained(backups)
    removed = [path for stamp, path in sorted(backups.items()) if stamp not in keep]
    for path in removed:
        path.unlink()
    return removed


def restore_check(container: str, *, user: str, data: bytes) -> RestoreCheck:
    """Restaura o dump num banco temporário do mesmo container, conta as linhas das
    tabelas principais e apaga o banco temporário (mesmo se algo falhar)."""
    base = ["docker", "exec", "-i", container]
    who = ["--username", user]
    _run([*base, "dropdb", *who, "--if-exists", CHECK_DATABASE], what="Limpar a conferência")
    _run([*base, "createdb", *who, CHECK_DATABASE], what="Criar o banco de conferência")
    try:
        _run(
            [*base, "pg_restore", *who, "--no-owner", "--no-privileges", "--exit-on-error",
             "--dbname", CHECK_DATABASE],
            data=data,
            what="O pg_restore",
        )  # fmt: skip
        row = _run(
            [*base, "psql", *who, "--dbname", CHECK_DATABASE, "--tuples-only",
             "--no-align", "--field-separator=|", "--command", _COUNT_QUERY],
            what="A contagem",
        )  # fmt: skip
    finally:
        _run([*base, "dropdb", *who, "--if-exists", CHECK_DATABASE], what="Apagar a conferência")
    *numbers, migration = row.decode().strip().split("|")
    return RestoreCheck(dict(zip(CHECKED_TABLES, map(int, numbers), strict=True)), migration)
