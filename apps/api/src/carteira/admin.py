"""Comandos de quem administra o servidor (rodam na máquina do servidor, nunca pela web).

    uv run python -m carteira.admin reset-link pessoa@exemplo.com --base-url http://localhost:3000
    uv run python -m carteira.admin backup-keygen --out D:\\chave-backup.txt
    uv run python -m carteira.admin backup
    uv run python -m carteira.admin backup-check <arquivo> --identity D:\\chave-backup.txt

- `reset-link`: link de redefinição de senha de uso único, válido por 30 minutos
  (ADR 0010). Entregue à pessoa por um canal de confiança; ele não é gravado em log.
- `backup-keygen`: par de chaves age. A privada vai para o arquivo (guarde fora desta
  máquina); a pública vai para `BACKUP_AGE_RECIPIENT` no `.env`.
- `backup`: dump cifrado em `BACKUP_DIR` e retenção de 7 diários, 4 semanais e 12 mensais.
- `backup-check`: decifra, restaura num banco temporário, conta as linhas e apaga.
- `backup-decrypt`: decifra um backup num arquivo novo, para restaurar à mão.
"""

import argparse
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters import postgres_backup
from carteira.adapters.persistence.db import (
    database_url,
    make_engine,
    make_session_factory,
    transaction,
)
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    PasswordResetRepository,
    UserRepository,
)
from carteira.application import passwords
from carteira.core.backup import BackupError, decrypt, new_key_pair
from carteira.core.config import Settings, get_settings
from carteira.domain.errors import DomainError

logger = logging.getLogger(__name__)
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _base(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        raise ValueError("--base-url precisa ser um endereço http(s), ex.: http://localhost:3000")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def issue_reset_link(
    factory: sessionmaker[Session], email: str, *, base_url: str, now: datetime | None = None
) -> str:
    """Link `<base>/redefinir-senha#<token>`; o token vai depois do `#`, que o navegador
    não envia ao servidor (fica fora de logs e do `Referer`)."""
    moment = now or datetime.now(UTC)
    base = _base(base_url)
    with transaction(factory) as session:
        user_id, token = passwords.create_reset_token(
            UserRepository(session), PasswordResetRepository(session), email=email, now=moment
        )
        AuditRepository(session).record(
            user_id, "password.reset_link", "Link de redefinição de senha gerado pelo administrador"
        )
    logger.info("password reset link issued user_id=%s", user_id)
    return f"{base}/redefinir-senha#{token}"


def current_migration() -> str:
    """A última migração do código (o backup restaurado precisa estar nela)."""
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    return head or ""


def keygen(out: Path) -> str:
    """Grava a chave privada em `out` (não sobrescreve) e devolve a pública."""
    private, public = new_key_pair()
    with out.open("x", encoding="utf-8") as file:  # "x": nunca apaga uma chave existente
        file.write(
            f"# Chave privada dos backups da Carteira. Guarde fora do computador.\n{private}\n"
        )
    return public


def run_backup(
    settings: Settings, *, container: str | None, now: datetime
) -> tuple[Path, list[Path]]:
    if not settings.backup_age_recipient:
        raise BackupError(
            "Configure BACKUP_AGE_RECIPIENT (chave pública age1...) no .env: "
            "o backup nunca é gravado sem cifra. Gere com: backup-keygen"
        )
    if not settings.backup_dir:
        raise BackupError("Configure BACKUP_DIR (pasta dos backups) no .env.")
    target = container or postgres_backup.compose_container()
    data = postgres_backup.dump(target, user=settings.postgres_user, database=settings.postgres_db)
    folder = Path(settings.backup_dir)
    written = postgres_backup.write(folder, data, recipient=settings.backup_age_recipient, now=now)
    removed = postgres_backup.prune(folder)
    logger.info("backup written bytes=%s removed=%s", written.stat().st_size, len(removed))
    return written, removed


def read_identity(identity_file: Path) -> str:
    for line in identity_file.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("AGE-SECRET-KEY-"):
            return line.strip()
    raise BackupError("O arquivo da chave não tem uma linha AGE-SECRET-KEY-.")


def decrypt_to(file: Path, identity_file: Path, out: Path) -> Path:
    """Decifra o backup em `out` para restaurar à mão (nunca sobrescreve: o arquivo sai
    **sem cifra**, apague-o logo depois)."""
    data = decrypt(file.read_bytes(), read_identity(identity_file))
    with out.open("xb") as target:
        target.write(data)
    return out


def run_check(
    settings: Settings, file: Path, identity_file: Path, *, container: str | None
) -> postgres_backup.RestoreCheck:
    data = decrypt(file.read_bytes(), read_identity(identity_file))
    target = container or postgres_backup.compose_container()
    return postgres_backup.restore_check(target, user=settings.postgres_user, data=data)


def _reset_link(args: argparse.Namespace) -> str:
    engine = make_engine(database_url(get_settings()))
    try:
        url = issue_reset_link(make_session_factory(engine), args.email, base_url=args.base_url)
    finally:
        engine.dispose()
    return f"Link de redefinição (uso único, vale 30 minutos). Envie só para a pessoa:\n{url}\n"


def _keygen(args: argparse.Namespace) -> str:
    public = keygen(Path(args.out))
    return (
        f"Chave privada gravada em {args.out}: guarde FORA deste computador "
        "(pendrive, gerenciador de senhas) e apague a cópia daqui.\n"
        f"Ponha a chave pública no .env:\nBACKUP_AGE_RECIPIENT={public}\n"
    )


def _backup(args: argparse.Namespace) -> str:
    written, removed = run_backup(get_settings(), container=args.container, now=datetime.now(UTC))
    return f"Backup cifrado: {written}\nAntigos apagados pela retenção: {len(removed)}\n"


def _check(args: argparse.Namespace) -> str:
    result = run_check(
        get_settings(), Path(args.file), Path(args.identity), container=args.container
    )
    expected = current_migration()
    lines = [f"{table}: {count}" for table, count in result.counts.items()]
    status = "OK" if result.migration == expected else f"ATENÇÃO: o código está na {expected}"
    return (
        "Backup restaurado num banco temporário (já apagado).\n"
        + "\n".join(lines)
        + f"\nMigração do backup: {result.migration} ({status})\n"
    )


def _decrypt(args: argparse.Namespace) -> str:
    out = decrypt_to(Path(args.file), Path(args.identity), Path(args.out))
    return f"Dump decifrado em {out}. Ele está SEM cifra: apague-o assim que restaurar.\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m carteira.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    link = commands.add_parser("reset-link", help="link de redefinição de senha (30 min)")
    link.add_argument("email")
    link.add_argument("--base-url", default="http://localhost:3000")
    link.set_defaults(run=_reset_link)
    key = commands.add_parser("backup-keygen", help="par de chaves age dos backups")
    key.add_argument("--out", required=True, help="arquivo novo para a chave privada")
    key.set_defaults(run=_keygen)
    backup = commands.add_parser("backup", help="backup cifrado com retenção 7/4/12")
    backup.add_argument("--container", help="container do PostgreSQL (padrão: serviço db)")
    backup.set_defaults(run=_backup)
    check = commands.add_parser("backup-check", help="restaura e confere um backup")
    check.add_argument("file")
    check.add_argument("--identity", required=True, help="arquivo da chave privada")
    check.add_argument("--container", help="container do PostgreSQL (padrão: serviço db)")
    check.set_defaults(run=_check)
    plain = commands.add_parser("backup-decrypt", help="decifra um backup para restaurar")
    plain.add_argument("file")
    plain.add_argument("--identity", required=True, help="arquivo da chave privada")
    plain.add_argument("--out", required=True, help="arquivo novo do dump (sem cifra)")
    plain.set_defaults(run=_decrypt)
    args = parser.parse_args(argv)

    try:
        message: str = args.run(args)
    except (DomainError, ValueError, OSError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
