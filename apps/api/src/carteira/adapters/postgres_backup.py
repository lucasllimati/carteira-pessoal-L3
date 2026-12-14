"""Dump, gravação, retenção, conferência e restauração dos backups (I/O; as regras ficam
em `core/backup.py`).

- `pg_dump` e `pg_restore` rodam **dentro** de containers (`docker exec`): a máquina não
  precisa ter o PostgreSQL instalado. Nenhum comando passa por shell; usuário, banco e
  container são validados antes de virar argumento.
- A **conferência** restaura num container descartável, **sem rede** e longe do banco de
  produção (`docker run --rm --network none`), apagado no fim mesmo se algo falhar.
- A **segunda cópia** (opcional) copia o arquivo já cifrado para outra pasta, com a mesma
  retenção.
- A **restauração** manda o dump por stdin (nenhum arquivo em claro no disco) e só num
  banco vazio.
- As mensagens de erro não repetem a saída do banco (que pode ter dados).
"""

import logging
import os
import re
import secrets
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from carteira.core.backup import BackupError, backup_name, in_future, retained, stamp_of

logger = logging.getLogger(__name__)

CHECK_IMAGE = "postgres:16-alpine"  # a mesma do docker-compose
CHECKED_TABLES = ("users", "portfolios", "trades", "income_events", "holdings", "audit_events")
# Consulta fixa, na mesma ordem de CHECKED_TABLES, e a versão da migração no fim.
_COUNT_QUERY = (
    "SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM portfolios), "
    "(SELECT count(*) FROM trades), (SELECT count(*) FROM income_events), "
    "(SELECT count(*) FROM holdings), (SELECT count(*) FROM audit_events), "
    "(SELECT version_num FROM alembic_version)"
)
_TABLES_QUERY = "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"
# Todas as tabelas do dump restaurado entram na contagem (as de CHECKED_TABLES já vêm na
# consulta fixa; `alembic_version` só dá a versão). Backup antigo simplesmente tem menos.
_SKIPPED = {*CHECKED_TABLES, "alembic_version"}
_NAMES_QUERY = "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
_IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,62}")
_CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}")
_TIMEOUT_SECONDS = 600
_READY_SECONDS = 60
_PARTIAL = ".parcial"
_BINARY = getattr(os, "O_BINARY", 0)  # Windows: sem tradução de fim de linha


@dataclass(frozen=True, slots=True)
class RestoreCheck:
    counts: dict[str, int]
    migration: str


@dataclass(frozen=True, slots=True)
class Pruned:
    removed: list[Path] = field(default_factory=list)
    future: list[Path] = field(default_factory=list)
    failed: list[Path] = field(default_factory=list)


def _identifier(value: str, what: str) -> str:
    if not _IDENTIFIER.fullmatch(value):
        raise BackupError(f"{what} inválido: use só letras, números e _.")
    return value


def _container(value: str) -> str:
    if not _CONTAINER.fullmatch(value):
        raise BackupError("Nome de container inválido.")
    return value


def _run(args: list[str], *, data: bytes | None = None, what: str) -> bytes:
    try:
        done = subprocess.run(  # noqa: S603 - lista fixa de argumentos validados, sem shell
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
    return _container(container[0])


# Cache público de fechamentos (ADR 0006): rebuscado pelo app, e a cobertura vai junto
# para o restaurado não achar que já tem a série (DE-13). As tabelas ficam, vazias.
CACHE_TABLES = ("price_history", "price_coverage")


def dump(container: str, *, user: str, database: str) -> bytes:
    """`pg_dump --format=custom` (comprimido), sem dono nem permissões no arquivo e sem os
    dados do cache público de preços."""
    data = _run(
        [
            "docker", "exec", _container(container), "pg_dump", "--format=custom",
            "--no-owner", "--no-privileges", f"--username={_identifier(user, 'Usuário')}",
            f"--dbname={_identifier(database, 'Banco')}",
            *(f"--exclude-table-data={table}" for table in CACHE_TABLES),
        ],
        what="O pg_dump",
    )  # fmt: skip
    if not data.startswith(b"PGDMP"):
        raise BackupError("O pg_dump não devolveu um dump válido.")
    return data


def write(folder: Path, sealed: bytes, *, now: datetime) -> Path:
    """Grava o backup já cifrado, primeiro num temporário e depois renomeado: nunca fica
    meio arquivo com nome de backup. Temporários de falhas antigas são apagados."""
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob(f"carteira-*{_PARTIAL}"):
        stale.unlink(missing_ok=True)
    target = folder / backup_name(now)
    partial = target.with_name(target.name + _PARTIAL)
    partial.write_bytes(sealed)
    partial.replace(target)
    return target


def copy(written: Path, folder: Path) -> Path:
    """Segunda cópia (D4): o **mesmo arquivo já cifrado**, byte a byte, gravado na outra
    pasta do mesmo jeito atômico (temporário e depois renomeado). Nada é decifrado."""
    folder.mkdir(parents=True, exist_ok=True)
    for stale in folder.glob(f"carteira-*{_PARTIAL}"):
        stale.unlink(missing_ok=True)
    target = folder / written.name
    partial = target.with_name(target.name + _PARTIAL)
    # O_EXCL: nunca segue um link plantado com o nome do temporário.
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _BINARY, 0o600)
    with os.fdopen(descriptor, "wb") as out, written.open("rb") as source:
        shutil.copyfileobj(source, out)
    partial.replace(target)
    return target


def latest(folder: Path, *, now: datetime) -> datetime | None:
    """O instante do backup mais recente pelo nome (só arquivos; datas no futuro não
    contam). Pasta ausente ou ilegível = nenhum."""
    try:
        stamps = [
            stamp
            for path in folder.iterdir()
            if (stamp := stamp_of(path.name)) is not None
            and not in_future(stamp, now)
            and not path.is_symlink()
            and path.is_file()
        ]
    except OSError:
        return None
    return max(stamps, default=None)


def prune(folder: Path, *, now: datetime, keep: Path) -> Pruned:
    """Apaga os backups fora da retenção (7/4/12). Nunca apaga `keep` (o recém-gravado),
    datas no futuro, links nem nada que não tenha o nome de backup. Falha ao apagar
    (arquivo preso pela sincronização) vira aviso, não erro."""
    result = Pruned()
    backups: dict[datetime, Path] = {}
    for path in folder.iterdir():
        stamp = stamp_of(path.name)
        if stamp is None or path.is_symlink() or not path.is_file():
            continue
        backups[stamp] = path
        if in_future(stamp, now):
            result.future.append(path)
    keepers = retained(backups, now)
    for stamp, path in sorted(backups.items()):
        if stamp in keepers or path == keep:
            continue
        try:
            path.unlink()
        except OSError:
            result.failed.append(path)
            continue
        result.removed.append(path)
    return result


def _wait_ready(name: str) -> None:
    """O PostgreSQL do container novo aceita conexão TCP (a inicialização só escuta no
    socket; o servidor definitivo, em 127.0.0.1)."""
    deadline = time.monotonic() + _READY_SECONDS
    while time.monotonic() < deadline:
        probe = ["docker", "exec", name, "pg_isready", "--host=127.0.0.1", "--username=check"]
        ready = subprocess.run(probe, capture_output=True, check=False)  # noqa: S603 - fixos
        if ready.returncode == 0:
            return
        time.sleep(0.5)
    raise BackupError("O banco de conferência não subiu a tempo.")


def restore_check(data: bytes, *, image: str = CHECK_IMAGE) -> RestoreCheck:
    """Restaura o dump num container descartável sem rede, conta as linhas das tabelas
    principais, lê a migração e apaga o container (sempre)."""
    name = f"carteira-restore-check-{secrets.token_hex(4)}"
    _run(
        [
            "docker", "run", "--detach", "--rm", "--network=none", f"--name={name}",
            "--env=POSTGRES_USER=check", "--env=POSTGRES_DB=check",
            "--env=POSTGRES_HOST_AUTH_METHOD=trust", image,
        ],
        what="Subir o banco de conferência",
    )  # fmt: skip
    try:
        _wait_ready(name)
        base = ["docker", "exec", "-i", name]
        who = ["--host=127.0.0.1", "--username=check", "--dbname=check"]
        _run(
            [*base, "pg_restore", *who, "--no-owner", "--no-privileges", "--exit-on-error"],
            data=data,
            what="O pg_restore",
        )
        row = _run(
            [*base, "psql", *who, "--tuples-only", "--no-align", "--field-separator=|",
             f"--command={_COUNT_QUERY}"],
            what="A contagem",
        )  # fmt: skip
        later = _count_later([*base, "psql", *who, "--tuples-only", "--no-align"])
    finally:
        try:
            _run(["docker", "rm", "--force", name], what="Apagar o banco de conferência")
        except BackupError:
            logger.warning("restore check container left behind name=%s", name)
    *numbers, migration = row.decode().strip().split("|")
    counts = dict(zip(CHECKED_TABLES, map(int, numbers), strict=True))
    return RestoreCheck(counts | later, migration)


def _count_later(psql: list[str]) -> dict[str, int]:
    """Linhas de todas as outras tabelas do dump restaurado. Os nomes vêm do catálogo e só
    entram na consulta se forem identificadores simples (entre aspas)."""
    found = _run([*psql, f"--command={_NAMES_QUERY}"], what="A contagem").decode().split()
    present = sorted(t for t in found if t not in _SKIPPED and _IDENTIFIER.fullmatch(t))
    if not present:
        return {}
    query = "SELECT " + ", ".join(f'(SELECT count(*) FROM "{t}")' for t in present)  # noqa: S608
    row = _run([*psql, "--field-separator=|", f"--command={query}"], what="A contagem")
    return dict(zip(present, map(int, row.decode().strip().split("|")), strict=True))


def restore(container: str, *, user: str, database: str, data: bytes) -> None:
    """Restaura o dump por stdin no banco do app, **só se ele estiver vazio** (sem tabelas):
    nunca mistura um backup com dados existentes."""
    base = ["docker", "exec", "-i", _container(container)]
    who = [
        f"--username={_identifier(user, 'Usuário')}",
        f"--dbname={_identifier(database, 'Banco')}",
    ]
    tables = _run(
        [*base, "psql", *who, "--tuples-only", "--no-align", f"--command={_TABLES_QUERY}"],
        what="Conferir se o banco está vazio",
    )
    if int(tables.decode().strip() or "0") > 0:
        raise BackupError(
            "O banco já tem tabelas: a restauração só roda num banco vazio. Veja o runbook "
            "(apagar o volume ou o banco antes de restaurar)."
        )
    # Transação única: se algo falhar no meio, o banco continua vazio em vez de meio restaurado.
    _run(
        [
            *base,
            "pg_restore",
            *who,
            "--no-owner",
            "--no-privileges",
            "--exit-on-error",
            "--single-transaction",
        ],
        data=data,
        what="O pg_restore",
    )
