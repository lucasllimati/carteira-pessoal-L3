"""Backup do banco: nome do arquivo, retenção e cifra `age` (X25519, biblioteca pyrage).

O dump é cifrado para uma **chave pública**; a privada fica fora da máquina. Assim, quem
tem acesso ao computador e à pasta de backups não lê os backups. Nada aqui faz I/O:
o dump e a restauração ficam em `carteira.admin`.

Retenção: o mais recente de cada um dos últimos 7 dias com backup, de cada uma das
últimas 4 semanas ISO e de cada um dos últimos 12 meses (7 diários, 4 semanais e
12 mensais).
"""

import re
from collections.abc import Callable, Hashable, Iterable
from datetime import UTC, datetime

import pyrage

from carteira.domain.errors import DomainError

SUFFIX = ".dump.age"
KEEP_DAILY = 7
KEEP_WEEKLY = 4
KEEP_MONTHLY = 12
_NAME = re.compile(r"carteira-(\d{8}T\d{6}Z)\.dump\.age")
_STAMP = "%Y%m%dT%H%M%SZ"


class BackupError(DomainError):
    """Chave inválida ou backup que não abre."""


def backup_name(moment: datetime) -> str:
    return f"carteira-{moment.astimezone(UTC).strftime(_STAMP)}{SUFFIX}"


def stamp_of(name: str) -> datetime | None:
    """O instante do backup pelo nome; `None` se o arquivo não é um backup nosso."""
    found = _NAME.fullmatch(name)
    if found is None:
        return None
    return datetime.strptime(found.group(1), _STAMP).replace(tzinfo=UTC)


def _latest_per(
    stamps: list[datetime], key: Callable[[datetime], Hashable], count: int
) -> set[datetime]:
    """O mais recente de cada período, dos `count` períodos mais recentes."""
    chosen: dict[Hashable, datetime] = {}
    for stamp in stamps:  # já do mais novo para o mais velho
        period = key(stamp)
        if period not in chosen:
            if len(chosen) == count:
                break
            chosen[period] = stamp
    return set(chosen.values())


def retained(stamps: Iterable[datetime]) -> set[datetime]:
    """Quais backups ficam (7 diários, 4 semanais, 12 mensais); o resto pode ser apagado."""
    ordered = sorted(set(stamps), reverse=True)
    return (
        _latest_per(ordered, lambda s: s.date(), KEEP_DAILY)
        | _latest_per(ordered, lambda s: s.isocalendar()[:2], KEEP_WEEKLY)
        | _latest_per(ordered, lambda s: (s.year, s.month), KEEP_MONTHLY)
    )


def new_key_pair() -> tuple[str, str]:
    """(chave privada `AGE-SECRET-KEY-...`, chave pública `age1...`)."""
    identity = pyrage.x25519.Identity.generate()
    return str(identity), str(identity.to_public())


def encrypt(data: bytes, recipient: str) -> bytes:
    try:
        public = pyrage.x25519.Recipient.from_str(recipient.strip())
    except pyrage.RecipientError:
        raise BackupError(
            "Chave pública de backup inválida (BACKUP_AGE_RECIPIENT deve começar com age1)."
        ) from None
    sealed: bytes = pyrage.encrypt(data, [public])
    return sealed


def decrypt(data: bytes, identity: str) -> bytes:
    try:
        private = pyrage.x25519.Identity.from_str(identity.strip())
    except pyrage.IdentityError:
        raise BackupError("Chave privada de backup inválida.") from None
    try:
        opened: bytes = pyrage.decrypt(data, [private])
    except pyrage.DecryptError:
        raise BackupError(
            "O backup não abre com essa chave (chave errada ou arquivo corrompido)."
        ) from None
    return opened
