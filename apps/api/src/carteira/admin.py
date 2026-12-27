"""Comandos de quem administra o servidor (rodam na máquina do servidor, nunca pela web).

    uv run python -m carteira.admin reset-link pessoa@exemplo.com --base-url http://localhost:3000
    uv run python -m carteira.admin invite --base-url https://carteira.exemplo.com
    uv run python -m carteira.admin invite-list
    uv run python -m carteira.admin invite-revoke <código>
    uv run python -m carteira.admin disable-2fa pessoa@exemplo.com --yes
    uv run python -m carteira.admin grant-admin pessoa@exemplo.com
    uv run python -m carteira.admin revoke-admin pessoa@exemplo.com
    uv run python -m carteira.admin db-role
    uv run python -m carteira.admin backup-keygen --out E:/chave-backup.agekey
    uv run python -m carteira.admin backup
    uv run python -m carteira.admin backup-check <arquivo> --identity E:/chave-backup.agekey
    uv run python -m carteira.admin backup-restore <arquivo> --identity E:/chave.agekey --yes
    uv run python -m carteira.admin rotate-master-key --yes
    uv run python -m carteira.admin warm-prices ITSA4 PETR4 --currency BRL

- `reset-link`: link de redefinição de senha de uso único, válido por 30 minutos
  (ADR 0010). Entregue à pessoa por um canal de confiança; ele não é gravado em log.
- `disable-2fa`: desliga a verificação em duas etapas de quem perdeu o celular e os códigos de
  recuperação, encerra as sessões e registra na atividade da pessoa. Confira antes, por voz ou
  pessoalmente, que o pedido é mesmo dela (runbook `password-reset.md`).
- `grant-admin` e `revoke-admin`: dá ou retira o acesso à tela Administração (ADR 0033). A
  conta precisa ter a verificação em duas etapas ligada. Não há como fazer isso pela web.
- `db-role`: cria (ou atualiza) o papel de execução da API no banco, só com leitura e gravação
  de linhas (R5). Usa `POSTGRES_APP_USER` e `POSTGRES_APP_PASSWORD` do `.env`.
- `invite`: convite de uso único para abrir uma conta, válido por 7 dias. Vale também onde o
  cadastro está fechado. Entregue à pessoa por um canal de confiança; não é gravado em log.
- `invite-list`: todos os convites (código curto, emitido em, vence em, situação). `invite-revoke`:
  cancela um pendente pelo código mostrado na lista.
- `backup-keygen`: par de chaves age. A privada vai para um arquivo novo **fora** do
  repositório e da pasta de backups (guarde fora desta máquina); a pública vai para
  `BACKUP_AGE_RECIPIENT` no `.env`.
- `backup`: dump cifrado e autenticado (HMAC com a chave dos HMACs: `APP_HASH_KEY` ou a
  `APP_MASTER_KEY`) em `BACKUP_DIR`, com retenção de 7 diários, 4 semanais e 12 mensais. Com
  `BACKUP_COPY_DIR` (fora do repositório), copia o mesmo arquivo cifrado para lá, com a
  mesma retenção (D4).
- `backup-check`: confere a origem, restaura num container descartável sem rede, conta
  as linhas e apaga o container.
- `backup-restore`: confere a origem e restaura por stdin no banco do app, só se ele
  estiver vazio. Nenhum arquivo em claro vai para o disco.
- `rotate-master-key`: troca a `APP_MASTER_KEY` (runbook `key-rotation.md`). Pede a chave
  nova sem eco (nunca por argumento: ficaria no histórico), exige `APP_HASH_KEY` no `.env`
  e cifra de novo, numa transação, as chaves de dados e todos os campos cifrados.
- `warm-prices`: aquece o cache público de cotações (DE-4) com a série inteira dos códigos
  digitados, para a primeira tela não esperar a busca desde 2000. Só os códigos que você
  digitou vão ao Yahoo: o comando não lê a carteira de ninguém. Cada ativo é gravado e
  confirmado na hora; rodar de novo só pede o que falta.
"""

import argparse
import getpass
import logging
import os
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters import postgres_backup
from carteira.adapters.market_data.yahoo import YahooQuoteProvider
from carteira.adapters.persistence.administration import AdminRepository
from carteira.adapters.persistence.db import (
    database_url,
    make_engine,
    make_session_factory,
    transaction,
)
from carteira.adapters.persistence.db_role import ensure_app_role
from carteira.adapters.persistence.key_rotation import KeyRotationRepository
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    InviteRepository,
    PasswordResetRepository,
    PriceHistoryRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)
from carteira.application import administration, invites, maintenance, passwords
from carteira.application.key_rotation import (
    KeyRotationError,
    RotationResult,
    rotate_master_key,
    verify_hash_key,
)
from carteira.application.price_history import HISTORY_START, closes_for
from carteira.core.backup import BackupError, new_key_pair, seal, unseal
from carteira.core.config import Settings, get_settings
from carteira.core.crypto import master_key_ready
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency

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


def disable_two_factor(factory: sessionmaker[Session], email: str) -> None:
    """Desliga a segunda etapa e encerra tudo o que estava aberto (sessões e desafios)."""
    with transaction(factory) as session:
        user = UserRepository(session).get_by_email(email.strip().lower())
        if user is None:
            raise ValueError("Nenhuma conta com esse e-mail.")
        administration.remove_second_step(people_of(session), user.id)
    logger.warning("two factor disabled by admin user_id=%s", user.id)


def people_of(session: Session) -> administration.People:
    return administration.People(
        admin=AdminRepository(session),
        users=UserRepository(session),
        sessions=SessionRepository(session),
        second=TwoFactorRepository(session),
        resets=PasswordResetRepository(session),
        passkeys=PasskeyRepository(session),
        audit=AuditRepository(session),
    )


def set_administrator(factory: sessionmaker[Session], email: str, *, allowed: bool) -> None:
    """Dá ou retira o acesso à tela Administração."""
    change = administration.grant_admin if allowed else administration.revoke_admin
    with transaction(factory) as session:
        change(people_of(session), email)
    logger.warning("administrator access changed allowed=%s", allowed)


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


def cleanup(factory: sessionmaker[Session], *, audit_days: int, now: datetime | None = None) -> str:
    """Apaga o que venceu e não serve mais: sessões, desafios do 2FA, links de redefinição,
    convites (estes só depois de 30 dias, para o `invite-list` ainda mostrar o recente) e a
    auditoria com mais de `audit_days` dias (D3: 730 por padrão)."""
    moment = now or datetime.now(UTC)
    with transaction(factory) as session:
        gone = maintenance.purge_expired(session, moment, audit_keep=timedelta(days=audit_days))
    return (
        f"Apagados: {gone.sessions} sessões, {gone.challenges} desafios do 2FA, "
        f"{gone.resets} links de redefinição, {gone.invites} convites, "
        f"{gone.audit_events} eventos de auditoria antigos, "
        f"{gone.trash} itens vencidos da lixeira.\n"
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


def _auth_key(settings: Settings) -> str:
    """A chave que autentica os backups: a dos HMACs (`APP_HASH_KEY` ou a mestra)."""
    key = settings.hash_key
    if not master_key_ready(key):
        raise BackupError("Configure a APP_MASTER_KEY: ela autentica os backups.")
    return key


def copy_folder(settings: Settings) -> Path | None:
    """A pasta da segunda cópia (D4), ou `None` se desligada. Recusa o repositório (o
    `.gitignore` não é proteção: um `git add` errado publicaria os backups) e a própria
    pasta principal (não seria uma segunda cópia)."""
    if not settings.backup_copy_dir:
        return None
    folder = Path(settings.backup_copy_dir)
    if _inside(folder, REPOSITORY):
        raise BackupError("BACKUP_COPY_DIR precisa ficar fora do repositório do projeto.")
    primary = Path(settings.backup_dir) if settings.backup_dir else None
    if primary is not None and (_inside(folder, primary) or _inside(primary, folder)):
        raise BackupError(
            "BACKUP_COPY_DIR precisa ser outra pasta, fora da BACKUP_DIR (nem dentro dela)."
        )
    return folder


@dataclass(frozen=True, slots=True)
class CopyResult:
    path: Path | None
    pruned: postgres_backup.Pruned
    failed: bool


def run_copy(
    settings: Settings, written: Path, *, now: datetime, prune: bool = True
) -> CopyResult | None:
    """Copia o backup já cifrado para a `BACKUP_COPY_DIR` e aplica a mesma retenção. Uma
    falha (disco desligado) não desfaz o backup principal: vira aviso."""
    folder = copy_folder(settings)
    if folder is None:
        return None
    try:
        copied = postgres_backup.copy(written, folder)
        pruned = (
            postgres_backup.prune(folder, now=now, keep=copied)
            if prune
            else postgres_backup.Pruned([], [], [])
        )
    except OSError as exc:
        logger.warning("backup copy failed error=%s", type(exc).__name__)
        return CopyResult(None, postgres_backup.Pruned([], [], []), failed=True)
    logger.info("backup copied removed=%s", len(pruned.removed))
    return CopyResult(copied, pruned, failed=False)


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
    auth_key = _auth_key(settings)
    copy_folder(settings)  # configuração errada falha antes do dump
    target = container or postgres_backup.compose_container()
    data = postgres_backup.dump(target, user=settings.postgres_user, database=settings.postgres_db)
    sealed = seal(data, recipient=settings.backup_age_recipient, auth_key=auth_key)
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
        file.read_bytes(), identity=read_identity(identity_file), auth_key=_auth_key(settings)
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


def warm_prices(
    factory: sessionmaker[Session],
    provider: PriceHistoryProvider,
    codes: list[str],
    currency: Currency,
    today: date,
) -> str:
    """Busca o que falta da série de cada código (desde `HISTORY_START` até ontem) e diz
    quantos fechamentos ficaram guardados. Código inválido para tudo antes de qualquer busca."""
    tickers = sorted({normalize_ticker(code) for code in codes})
    wanted: dict[str, tuple[Currency, date | None]] = dict.fromkeys(tickers, (currency, None))
    yesterday = today - timedelta(days=1)
    with transaction(factory) as session:
        store = PriceHistoryRepository(session, writer=factory)
        closes_for(store, provider, wanted, [], today, remember_empty=False)
        saved = store.closes_between([(t, currency) for t in tickers], HISTORY_START, yesterday)
    lines = []
    for ticker in tickers:
        closes = saved.get(ticker, {})
        if closes:
            last = max(closes).strftime("%d/%m/%Y")
            lines.append(f"{ticker}: {len(closes)} fechamentos até {last}")
        else:
            lines.append(f"{ticker}: sem fechamentos (confira o código)")
    return "\n".join(lines) + "\n"


def _local_today(settings: Settings) -> date:
    return datetime.now(UTC).astimezone(ZoneInfo(settings.app_timezone)).date()


def _warm_prices(args: argparse.Namespace) -> str:
    settings = get_settings()
    engine = make_engine(database_url(settings))
    provider = YahooQuoteProvider()
    try:
        return warm_prices(
            make_session_factory(engine),
            provider,
            args.codes,
            Currency(args.currency),
            _local_today(settings),
        )
    finally:
        engine.dispose()


def _reset_link(args: argparse.Namespace) -> str:
    engine = make_engine(database_url(get_settings()))
    try:
        url = issue_reset_link(make_session_factory(engine), args.email, base_url=args.base_url)
    finally:
        engine.dispose()
    return f"Link de redefinição (uso único, vale 30 minutos). Envie só para a pessoa:\n{url}\n"


def _disable_two_factor(args: argparse.Namespace) -> str:
    if not args.yes:
        raise ValueError(
            "Isso tira uma proteção da conta. Confirme com a pessoa (por voz ou pessoalmente) "
            "e rode de novo com --yes."
        )
    engine = make_engine(database_url(get_settings()))
    try:
        disable_two_factor(make_session_factory(engine), args.email)
    finally:
        engine.dispose()
    return "Verificação desligada e sessões encerradas. Peça para ligar de novo ao entrar.\n"


def _grant_admin(args: argparse.Namespace) -> str:
    allowed: bool = args.allowed
    engine = make_engine(database_url(get_settings()))
    try:
        set_administrator(make_session_factory(engine), args.email, allowed=allowed)
    finally:
        engine.dispose()
    if allowed:
        return "Pronto. Abra o app com essa conta e entre em Administração, no menu.\n"
    return "Acesso à Administração retirado.\n"


def _db_role(args: argparse.Namespace) -> str:
    settings = get_settings()
    if not settings.postgres_app_user:
        if args.if_configured:
            return ""
        raise ValueError(
            "Ponha POSTGRES_APP_USER e POSTGRES_APP_PASSWORD no .env (docs/runbooks/production.md)."
        )
    engine = make_engine(database_url(settings))
    try:
        ensure_app_role(
            engine,
            role=settings.postgres_app_user,
            password=settings.postgres_app_password.get_secret_value(),
        )
    finally:
        engine.dispose()
    return f"Papel {settings.postgres_app_user} pronto. Reinicie a API para usá-lo.\n"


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
    settings = get_settings()
    engine = make_engine(database_url(settings))
    try:
        return cleanup(make_session_factory(engine), audit_days=settings.audit_retention_days)
    finally:
        engine.dispose()


def rotate_keys(
    factory: sessionmaker[Session], settings: Settings, new_key: str, *, force: bool = False
) -> RotationResult:
    """Troca a chave mestra no banco (a do `.env` é a antiga). Recusa sem `APP_HASH_KEY`:
    sem ela, os HMACs passariam a usar a chave nova e deixariam de bater (importações
    duplicadas, códigos de recuperação e backups recusados). Recusa também com outras
    conexões no banco (a API no ar), salvo `force`: um pedido que já abriu a chave antiga
    poderia gravar depois da troca."""
    if not settings.app_hash_key.get_secret_value():
        raise KeyRotationError(
            "Antes de trocar, ponha no .env APP_HASH_KEY com o valor ATUAL da APP_MASTER_KEY "
            "(veja docs/runbooks/key-rotation.md)."
        )
    with transaction(factory) as session:
        repo = KeyRotationRepository(session)
        if not force and repo.other_connections() > 0:
            raise KeyRotationError(
                "Há outras conexões no banco: pare a API antes de trocar a chave (ou, se tiver "
                "certeza de que nada está gravando, rode com --force)."
            )
        result = rotate_master_key(
            repo,
            old_key=settings.app_master_key.get_secret_value(),
            new_key=new_key.strip(),
            hash_key=settings.hash_key,
        )
    logger.info(
        "master key rotated users=%d already=%d values=%d",
        result.rotated,
        result.already,
        result.values,
    )
    return result


def _rotate(args: argparse.Namespace) -> str:
    if not args.yes:
        raise KeyRotationError(
            "A troca cifra de novo os dados com a chave nova. Faça um backup antes e rode de "
            "novo com --yes (passo a passo em docs/runbooks/key-rotation.md)."
        )
    settings = get_settings()
    new_key = getpass.getpass("Nova APP_MASTER_KEY (não aparece na tela): ")
    engine = make_engine(database_url(settings))
    try:
        result = rotate_keys(make_session_factory(engine), settings, new_key, force=args.force)
    finally:
        engine.dispose()
    return (
        f"Chave trocada: {result.rotated} pessoa(s) cifradas de novo ({result.values} campos); "
        f"{result.already} já estavam na chave nova.\n"
        "Agora troque a APP_MASTER_KEY no .env pela nova e reinicie a API.\n"
    )


def _invite_revoke(args: argparse.Namespace) -> str:
    engine = make_engine(database_url(get_settings()))
    try:
        revoke_invite(make_session_factory(engine), args.code)
    finally:
        engine.dispose()
    return "Convite cancelado.\n"


def _keygen(args: argparse.Namespace) -> str:
    settings = get_settings()
    folders = [settings.backup_dir, settings.backup_copy_dir]
    forbidden = [REPOSITORY, *(Path(folder) for folder in folders if folder)]
    public = keygen(Path(args.out), forbidden=forbidden)
    return (
        f"Chave privada gravada em {args.out}: guarde FORA deste computador "
        "(pendrive, gerenciador de senhas).\n"
        f"Ponha a chave pública no .env:\nBACKUP_AGE_RECIPIENT={public}\n"
    )


def check_hash_key(factory: sessionmaker[Session], settings: Settings) -> None:
    """Antes do backup: a chave que vai assiná-lo é a que gerou os HMACs do banco."""
    with transaction(factory) as session:
        verify_hash_key(
            KeyRotationRepository(session),
            hash_key=settings.hash_key,
            master_key=settings.app_master_key.get_secret_value(),
        )


def _backup(args: argparse.Namespace) -> str:
    settings = get_settings()
    engine = make_engine(database_url(settings))
    try:
        check_hash_key(make_session_factory(engine), settings)
    finally:
        engine.dispose()
    now = datetime.now(UTC)
    written, pruned = run_backup(
        settings, container=args.container, now=now, prune=not args.keep_all
    )
    lines = [f"Backup cifrado: {written}", f"Antigos apagados pela retenção: {len(pruned.removed)}"]
    copied = run_copy(settings, written, now=now, prune=not args.keep_all)
    if copied is not None and copied.failed:
        lines.append(
            "AVISO: a segunda cópia (BACKUP_COPY_DIR) falhou (disco desligado ou sem espaço?). "
            "O backup principal foi gravado."
        )
    elif copied is not None:
        lines.append(
            f"Segunda cópia: {copied.path} (antigos apagados: {len(copied.pruned.removed)})"
        )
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


def _administrator_parsers(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    grant = commands.add_parser("grant-admin", help="dá acesso à tela Administração")
    grant.add_argument("email")
    grant.set_defaults(run=_grant_admin, allowed=True)
    ungrant = commands.add_parser("revoke-admin", help="retira o acesso à tela Administração")
    ungrant.add_argument("email")
    ungrant.set_defaults(run=_grant_admin, allowed=False)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m carteira.admin")
    commands = parser.add_subparsers(dest="command", required=True)
    link = commands.add_parser("reset-link", help="link de redefinição de senha (30 min)")
    link.add_argument("email")
    link.add_argument("--base-url", default="http://localhost:3000")
    link.set_defaults(run=_reset_link)
    second = commands.add_parser("disable-2fa", help="desliga o 2FA de quem perdeu o celular")
    second.add_argument("email")
    second.add_argument("--yes", action="store_true", help="confirma que falou com a pessoa")
    second.set_defaults(run=_disable_two_factor)
    _administrator_parsers(commands)
    role = commands.add_parser("db-role", help="papel de execução da API no banco")
    role.add_argument(
        "--if-configured", action="store_true", help="sem o papel no .env, não faz nada"
    )
    role.set_defaults(run=_db_role)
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
    rotate = commands.add_parser("rotate-master-key", help="troca a APP_MASTER_KEY")
    rotate.add_argument("--yes", action="store_true", help="confirma a troca")
    rotate.add_argument(
        "--force", action="store_true", help="troca mesmo com outras conexões no banco"
    )
    rotate.set_defaults(run=_rotate)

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
    warm = commands.add_parser("warm-prices", help="aquece o cache de cotações dos códigos dados")
    warm.add_argument("codes", nargs="+", help="códigos de negociação (ex.: ITSA4 PETR4)")
    warm.add_argument("--currency", choices=[c.value for c in Currency], default="BRL")
    warm.set_defaults(run=_warm_prices)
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
