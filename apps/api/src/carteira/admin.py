"""Comandos de quem administra o servidor (rodam na máquina do servidor, nunca pela web).

    uv run python -m carteira.admin reset-link pessoa@exemplo.com --base-url http://localhost:3000
    uv run python -m carteira.admin invite --base-url https://carteira.exemplo.com
    uv run python -m carteira.admin invite-list
    uv run python -m carteira.admin invite-revoke <código>
    uv run python -m carteira.admin backup-keygen --out E:/chave-backup.agekey
    uv run python -m carteira.admin backup
    uv run python -m carteira.admin backup-check <arquivo> --identity E:/chave-backup.agekey
    uv run python -m carteira.admin backup-restore <arquivo> --identity E:/chave.agekey --yes

- `reset-link`: link de redefinição de senha de uso único, válido por 30 minutos
  (ADR 0010). Entregue à pessoa por um canal de confiança; ele não é gravado em log.
- `invite`: convite de uso único para abrir uma conta, válido por 7 dias. Vale também onde o
  cadastro está fechado. Entregue à pessoa por um canal de confiança; não é gravado em log.
- `invite-list`: todos os convites (código curto, emitido em, vence em, situação). `invite-revoke`:
  cancela um pendente pelo código mostrado na lista.
- `backup-keygen`: par de chaves age. A privada vai para um arquivo novo **fora** do
  repositório e da pasta de backups (guarde fora desta máquina); a pública vai para
  `BACKUP_AGE_RECIPIENT` no `.env`.
- `backup`: dump cifrado e autenticado (HMAC com a `APP_MASTER_KEY`) em `BACKUP_DIR`, com
  retenção de 7 diários, 4 semanais e 12 mensais.
- `backup-check`: confere a origem, restaura num container descartável sem rede, conta
  as linhas e apaga o container.
- `backup-restore`: confere a origem e restaura por stdin no banco do app, só se ele
  estiver vazio. Nenhum arquivo em claro vai para o disco.
"""

import argparse
import logging
import os
import sys
from datetime import UTC, datetime, timedelta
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
    InviteRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.application import invites, passwords
from carteira.core.backup import BackupError, new_key_pair, seal, unseal
from carteira.core.config import Settings, get_settings
from carteira.core.crypto import master_key_ready
from carteira.domain.errors import DomainError

logger = logging.getLogger(__name__)
ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
REPOSITORY = Path(__file__).resolve().parents[4]
_KEY_FILE_MODE = 0o600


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


def issue_invite(
    factory: sessionmaker[Session], *, base_url: str, now: datetime | None = None
) -> str:
    """Link `<base>/#convite=<token>`; o token vai depois do `#` (fora de logs e do `Referer`)."""
    moment = now or datetime.now(UTC)
    base = _base(base_url)
    with transaction(factory) as session:
        token = invites.create_invite(InviteRepository(session), now=moment)
    logger.info("invite issued")
    return f"{base}/#convite={token}"


def list_invites(factory: sessionmaker[Session], *, now: datetime | None = None) -> str:
    """Uma linha por convite: código curto (começo do hash), datas e situação."""
    moment = now or datetime.now(UTC)
    with transaction(factory) as session:
        rows = InviteRepository(session).list_all()
        lines = []
        for row in rows:
            if row.used_at is not None:
                state = f"usado em {row.used_at:%d/%m/%Y %H:%M}"
            elif row.expires_at <= moment:
                state = "vencido"
            else:
                state = "pendente"
            lines.append(
                f"{row.token_hash[:8]}  emitido {row.created_at:%d/%m/%Y %H:%M}  "
                f"vence {row.expires_at:%d/%m/%Y %H:%M}  {state}"
            )
    return "\n".join(lines) if lines else "Nenhum convite."


def cleanup(factory: sessionmaker[Session], *, now: datetime | None = None) -> str:
    """Apaga o que venceu e não serve mais: sessões, desafios do 2FA, links de redefinição e
    convites (estes só depois de 30 dias, para o `invite-list` ainda mostrar o recente)."""
    moment = now or datetime.now(UTC)
    with transaction(factory) as session:
        sessions = SessionRepository(session).remove_expired(moment)
        challenges = TwoFactorRepository(session).remove_expired_challenges(moment)
        resets = PasswordResetRepository(session).remove_expired(moment)
        old_invites = InviteRepository(session).remove_old(moment - timedelta(days=30))
    return (
        f"Apagados: {sessions} sessões, {challenges} desafios do 2FA, "
        f"{resets} links de redefinição, {old_invites} convites.\n"
    )


def revoke_invite(factory: sessionmaker[Session], prefix: str) -> None:
    with transaction(factory) as session:
        invites.revoke_invite(InviteRepository(session), prefix)
    logger.info("invite revoked")


def current_migration() -> str:
    """A última migração do código (o backup restaurado precisa estar nela)."""
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    return head or ""


def _inside(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder.resolve())


def keygen(out: Path, *, forbidden: list[Path]) -> str:
    """Grava a chave privada num arquivo **novo** (nunca sobrescreve), com permissão só do
    dono onde o sistema permite, e devolve a pública. Recusa pastas onde a chave ficaria
    ao lado do que ela protege (o repositório, a pasta de backups)."""
    if any(_inside(out, folder) for folder in forbidden):
        raise BackupError(
            "Grave a chave fora do repositório e da pasta de backups (de preferência num "
            "pendrive): ao lado dos backups ela deixa de proteger."
        )
    private, public = new_key_pair()
    descriptor = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, _KEY_FILE_MODE)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(
            f"# Chave privada dos backups da Carteira. Guarde fora do computador.\n{private}\n"
        )
    return public


def _master(settings: Settings) -> str:
    key = settings.app_master_key.get_secret_value()
    if not master_key_ready(key):
        raise BackupError("Configure a APP_MASTER_KEY: ela autentica os backups.")
    return key


def run_backup(
    settings: Settings, *, container: str | None, now: datetime, prune: bool = True
) -> tuple[Path, postgres_backup.Pruned]:
    if not settings.backup_age_recipient:
        raise BackupError(
            "Configure BACKUP_AGE_RECIPIENT (chave pública age1...) no .env: "
            "o backup nunca é gravado sem cifra. Gere com: backup-keygen"
        )
    if not settings.backup_dir:
        raise BackupError("Configure BACKUP_DIR (pasta dos backups) no .env.")
    master = _master(settings)
    target = container or postgres_backup.compose_container()
    data = postgres_backup.dump(target, user=settings.postgres_user, database=settings.postgres_db)
    sealed = seal(data, recipient=settings.backup_age_recipient, master_key=master)
    folder = Path(settings.backup_dir)
    written = postgres_backup.write(folder, sealed, now=now)
    # Antes de uma migração nada sai: a cópia de mais cedo pode ser a única boa.
    pruned = (
        postgres_backup.prune(folder, now=now, keep=written)
        if prune
        else postgres_backup.Pruned([], [], [])
    )
    logger.info(
        "backup written bytes=%s removed=%s future=%s failed=%s",
        len(sealed),
        len(pruned.removed),
        len(pruned.future),
        len(pruned.failed),
    )
    return written, pruned


def read_identity(identity_file: Path) -> str:
    for line in identity_file.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("AGE-SECRET-KEY-"):
            return line.strip()
    raise BackupError("O arquivo da chave não tem uma linha AGE-SECRET-KEY-.")


def open_backup(settings: Settings, file: Path, identity_file: Path) -> bytes:
    """Decifra e confere que o backup é deste servidor (em memória; nada vai ao disco)."""
    return unseal(
        file.read_bytes(), identity=read_identity(identity_file), master_key=_master(settings)
    )


def run_check(settings: Settings, file: Path, identity_file: Path) -> postgres_backup.RestoreCheck:
    return postgres_backup.restore_check(open_backup(settings, file, identity_file))


def run_restore(
    settings: Settings, file: Path, identity_file: Path, *, container: str | None
) -> None:
    data = open_backup(settings, file, identity_file)
    target = container or postgres_backup.compose_container()
    postgres_backup.restore(
        target, user=settings.postgres_user, database=settings.postgres_db, data=data
    )


def _reset_link(args: argparse.Namespace) -> str:
    engine = make_engine(database_url(get_settings()))
    try:
        url = issue_reset_link(make_session_factory(engine), args.email, base_url=args.base_url)
    finally:
        engine.dispose()
    return f"Link de redefinição (uso único, vale 30 minutos). Envie só para a pessoa:\n{url}\n"


def _invite(args: argparse.Namespace) -> str:
    engine = make_engine(database_url(get_settings()))
    try:
        url = issue_invite(make_session_factory(engine), base_url=args.base_url)
    finally:
        engine.dispose()
    return f"Convite (uso único, vale 7 dias). Envie só para a pessoa:\n{url}\n"


def _invite_list(args: argparse.Namespace) -> str:
    del args
    engine = make_engine(database_url(get_settings()))
    try:
        return list_invites(make_session_factory(engine)) + "\n"
    finally:
        engine.dispose()


def _cleanup(args: argparse.Namespace) -> str:
    del args
    engine = make_engine(database_url(get_settings()))
    try:
        return cleanup(make_session_factory(engine))
    finally:
        engine.dispose()


def _invite_revoke(args: argparse.Namespace) -> str:
    engine = make_engine(database_url(get_settings()))
    try:
        revoke_invite(make_session_factory(engine), args.code)
    finally:
        engine.dispose()
    return "Convite cancelado.\n"


def _keygen(args: argparse.Namespace) -> str:
    settings = get_settings()
    forbidden = [REPOSITORY, *([Path(settings.backup_dir)] if settings.backup_dir else [])]
    public = keygen(Path(args.out), forbidden=forbidden)
    return (
        f"Chave privada gravada em {args.out}: guarde FORA deste computador "
        "(pendrive, gerenciador de senhas).\n"
        f"Ponha a chave pública no .env:\nBACKUP_AGE_RECIPIENT={public}\n"
    )


def _backup(args: argparse.Namespace) -> str:
    written, pruned = run_backup(
        get_settings(), container=args.container, now=datetime.now(UTC), prune=not args.keep_all
    )
    lines = [f"Backup cifrado: {written}", f"Antigos apagados pela retenção: {len(pruned.removed)}"]
    if pruned.future:
        lines.append(
            f"AVISO: {len(pruned.future)} backup(s) com data no futuro (relógio errado ou "
            "arquivo de outra máquina). Não foram apagados; confira a pasta."
        )
    if pruned.failed:
        lines.append(
            f"AVISO: {len(pruned.failed)} backup(s) antigo(s) não puderam ser apagados "
            "(arquivo em uso?). O backup novo foi gravado."
        )
    return "\n".join(lines) + "\n"


def _check(args: argparse.Namespace) -> str:
    result = run_check(get_settings(), Path(args.file), Path(args.identity))
    expected = current_migration()
    lines = [f"{table}: {count}" for table, count in result.counts.items()]
    status = "OK" if result.migration == expected else f"ATENÇÃO: o código está na {expected}"
    return (
        "Backup conferido num banco descartável (já apagado).\n"
        + "\n".join(lines)
        + f"\nMigração do backup: {result.migration} ({status})\n"
    )


def _restore(args: argparse.Namespace) -> str:
    if not args.yes:
        raise BackupError(
            "A restauração grava no banco do app. Confira o arquivo com backup-check e rode "
            "de novo com --yes."
        )
    run_restore(get_settings(), Path(args.file), Path(args.identity), container=args.container)
    return (
        "Backup restaurado. Rode as migrações (alembic upgrade head) e, se alguém pediu "
        "para apagar a conta depois desse backup, apague de novo (veja o runbook).\n"
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m carteira.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    link = commands.add_parser("reset-link", help="link de redefinição de senha (30 min)")
    link.add_argument("email")
    link.add_argument("--base-url", default="http://localhost:3000")
    link.set_defaults(run=_reset_link)
    invite = commands.add_parser("invite", help="convite de cadastro (uso único, 7 dias)")
    invite.add_argument("--base-url", default="http://localhost:3000")
    invite.set_defaults(run=_invite)
    listing = commands.add_parser("invite-list", help="convites emitidos e a situação de cada um")
    listing.set_defaults(run=_invite_list)
    revoke = commands.add_parser("invite-revoke", help="cancela um convite pendente")
    revoke.add_argument("code", help="começo do código mostrado em invite-list (6+ caracteres)")
    revoke.set_defaults(run=_invite_revoke)
    clean = commands.add_parser("cleanup", help="apaga sessões, links e convites vencidos")
    clean.set_defaults(run=_cleanup)

    key = commands.add_parser("backup-keygen", help="par de chaves age dos backups")
    key.add_argument("--out", required=True, help="arquivo novo para a chave privada")
    key.set_defaults(run=_keygen)
    backup = commands.add_parser("backup", help="backup cifrado com retenção 7/4/12")
    backup.add_argument("--container", help="container do PostgreSQL (padrão: serviço db)")
    backup.add_argument("--keep-all", action="store_true", help="não apaga backups antigos")
    backup.set_defaults(run=_backup)
    check = commands.add_parser("backup-check", help="confere um backup num banco descartável")
    check.add_argument("file")
    check.add_argument("--identity", required=True, help="arquivo da chave privada")
    check.set_defaults(run=_check)
    restore = commands.add_parser("backup-restore", help="restaura um backup no banco vazio")
    restore.add_argument("file")
    restore.add_argument("--identity", required=True, help="arquivo da chave privada")
    restore.add_argument("--container", help="container do PostgreSQL (padrão: serviço db)")
    restore.add_argument("--yes", action="store_true", help="confirma a restauração")
    restore.set_defaults(run=_restore)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        message: str = args.run(args)
    except (DomainError, ValueError, OSError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    sys.stdout.write(message)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
