"""Backup do banco: nome do arquivo, retenção, cifra `age` e autenticação.

- **Cifra:** age (X25519, biblioteca pyrage) para uma **chave pública**; a privada fica
  fora da máquina. Quem tem o computador ou a pasta de backups não lê os backups.
- **Autenticação:** o age não diz quem cifrou (qualquer um com a chave pública cifra).
  Por isso, dentro do arquivo cifrado vão um cabeçalho e um HMAC-SHA256 do dump com uma
  chave derivada da chave dos HMACs (`APP_HASH_KEY`, ou a `APP_MASTER_KEY` quando vazia:
  ela não muda na troca da chave mestra, então backups antigos continuam aceitos).
  Conferir e restaurar recusam backup sem HMAC válido: um dump plantado na pasta não roda no banco.
- **Retenção:** o mais recente de cada um dos últimos 7 dias, 4 semanas ISO e 12 meses,
  contados no fuso de São Paulo. Datas no futuro (relógio errado, arquivo de outra
  máquina) não ocupam vaga nem são apagadas: aparecem como aviso.

Nada aqui faz I/O: o dump e a restauração ficam em `adapters/postgres_backup.py`.
"""

import re
from collections.abc import Callable, Hashable, Iterable
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pyrage

from carteira.core.crypto import keyed_mac, keyed_mac_matches
from carteira.domain.errors import DomainError

SUFFIX = ".dump.age"
KEEP_DAILY = 7
KEEP_WEEKLY = 4
KEEP_MONTHLY = 12
LOCAL_ZONE = ZoneInfo("America/Sao_Paulo")
FUTURE_TOLERANCE = timedelta(days=1)
_NAME = re.compile(r"carteira-(\d{8}T\d{6}Z)\.dump\.age")
_STAMP = "%Y%m%dT%H%M%SZ"
_HEADER = b"CARTEIRA-BACKUP-1\n"
_TAG_BYTES = 32
_PURPOSE = "backup-auth"


class BackupError(DomainError):
    """Chave inválida, backup que não abre ou que não foi gerado por este servidor."""


def backup_name(moment: datetime) -> str:
    return f"carteira-{moment.astimezone(UTC).strftime(_STAMP)}{SUFFIX}"


def stamp_of(name: str) -> datetime | None:
    """O instante do backup pelo nome; `None` se o arquivo não é um backup nosso."""
    found = _NAME.fullmatch(name)
    if found is None:
        return None
    try:
        return datetime.strptime(found.group(1), _STAMP).replace(tzinfo=UTC)
    except ValueError:  # casa com o padrão, mas a data não existe (mês 13...)
        return None


def _latest_per(
    stamps: list[datetime], key: Callable[[datetime], Hashable], count: int
) -> set[datetime]:
    """O mais recente de cada período, dos `count` períodos mais recentes."""
    chosen: dict[Hashable, datetime] = {}
    for stamp in stamps:  # já do mais novo para o mais velho
        period = key(stamp.astimezone(LOCAL_ZONE))
        if period not in chosen:
            if len(chosen) == count:
                break
            chosen[period] = stamp
    return set(chosen.values())


def in_future(stamp: datetime, now: datetime) -> bool:
    return stamp > now + FUTURE_TOLERANCE


def retained(stamps: Iterable[datetime], now: datetime) -> set[datetime]:
    """Quais backups ficam (7 diários, 4 semanais, 12 mensais). Datas no futuro ficam
    sempre e não ocupam vaga: o resto pode ser apagado."""
    every = set(stamps)
    future = {stamp for stamp in every if in_future(stamp, now)}
    ordered = sorted(every - future, reverse=True)
    return (
        future
        | _latest_per(ordered, lambda s: s.date(), KEEP_DAILY)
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


def seal(dump: bytes, *, recipient: str, auth_key: str) -> bytes:
    """Cabeçalho + HMAC do dump (chave dos HMACs) + dump, cifrado para a chave pública."""
    tag = keyed_mac(auth_key, dump, purpose=_PURPOSE)
    return encrypt(_HEADER + tag + dump, recipient)


def unseal(sealed: bytes, *, identity: str, auth_key: str) -> bytes:
    """Decifra e confere que o backup foi gerado com esta chave dos HMACs."""
    opened = decrypt(sealed, identity)
    body = opened[len(_HEADER) :]
    tag, dump = body[:_TAG_BYTES], body[_TAG_BYTES:]
    if not opened.startswith(_HEADER) or not keyed_mac_matches(
        auth_key, dump, tag, purpose=_PURPOSE
    ):
        raise BackupError(
            "Backup recusado: não foi gerado por este servidor (ou a APP_MASTER_KEY é "
            "outra; veja APP_HASH_KEY). Não restaure arquivos de origem desconhecida."
        )
    return dump
