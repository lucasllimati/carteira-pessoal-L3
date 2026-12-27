"""Troca da chave mestra (`APP_MASTER_KEY`): `python -m carteira.admin rotate-master-key`.

Para cada pessoa com chave de dados (DEK):

1. se a DEK já abre com a chave **nova**, a pessoa já foi trocada (rodar de novo não muda
   nada: é idempotente, e também conserta quem ficou com a chave antiga depois de uma
   restauração);
2. senão, abre com a chave **antiga**, gera uma DEK nova, decifra cada campo cifrado
   (`SEALED_COLUMNS`) com a antiga e cifra de novo com a nova, no mesmo contexto, e grava
   a DEK nova embrulhada pela chave nova.

Tudo numa transação só (a do chamador): um campo que não abre desfaz a troca inteira e o
banco fica como estava. Os HMACs (deduplicação, número da conta, códigos de recuperação,
backups) usam a chave dos HMACs (`APP_HASH_KEY`), que não muda: sem o valor original eles
não podem ser refeitos. Antes de trocar, `verify_hash_key` confere que ela é a que gerou os
HMACs do banco (impressão em `key_checks`, gravada no fim de cada troca; sem impressão, ela
precisa ser igual à mestra atual, que fez todos os HMACs até a primeira troca). O `admin
backup` faz a mesma conferência.
"""

import base64
import hmac
import uuid
from copy import deepcopy
from dataclasses import dataclass

from carteira.adapters.persistence.key_rotation import SEALED_COLUMNS, KeyRotationRepository
from carteira.core.crypto import (
    DecryptionError,
    FieldCipher,
    keyed_hash,
    master_key_ready,
    new_wrapped_data_key,
)
from carteira.domain.errors import DomainError


class KeyRotationError(DomainError):
    """Chave inválida, igual à atual, ou um valor que não abre: nada foi gravado."""


@dataclass(frozen=True, slots=True)
class RotationResult:
    rotated: int
    already: int
    values: int


HASH_KEY_CHECK = "hash-key"
_FINGERPRINT_TEXT = "carteira-key-check"


def _same(a: str, b: str) -> bool:
    return base64.b64decode(a) == base64.b64decode(b)


def hash_key_fingerprint(hash_key: str) -> str:
    """Impressão da chave dos HMACs: HMAC de um texto fixo (não revela a chave)."""
    return keyed_hash(hash_key, _FINGERPRINT_TEXT, purpose="key-fingerprint")


def verify_hash_key(repo: KeyRotationRepository, *, hash_key: str, master_key: str) -> None:
    """A chave dos HMACs é a que gerou os HMACs do banco. Sem impressão gravada (nunca
    houve troca), todos foram feitos com a mestra, então as duas precisam ser iguais."""
    if not master_key_ready(hash_key):
        raise KeyRotationError("A APP_HASH_KEY não é válida (base64 de 32 bytes).")
    stored = repo.fingerprint(HASH_KEY_CHECK)
    if stored is None:
        if not _same(hash_key, master_key):
            raise KeyRotationError(
                "A APP_HASH_KEY precisa ter o mesmo valor da APP_MASTER_KEY atual: os HMACs "
                "deste banco foram feitos com ela (docs/runbooks/key-rotation.md)."
            )
        return
    if not hmac.compare_digest(stored, hash_key_fingerprint(hash_key)):
        raise KeyRotationError(
            "A APP_HASH_KEY não é a que gerou os HMACs deste banco (importações duplicariam e "
            "códigos de recuperação e backups seriam recusados). Confira o .env."
        )


def _check_keys(old_key: str, new_key: str, hash_key: str) -> None:
    if not master_key_ready(old_key):
        raise KeyRotationError("A APP_MASTER_KEY atual não é válida (base64 de 32 bytes).")
    if not master_key_ready(new_key):
        raise KeyRotationError("A chave nova precisa ser base64 de 32 bytes.")
    if not master_key_ready(hash_key):
        raise KeyRotationError("A APP_HASH_KEY não é válida (base64 de 32 bytes).")
    if _same(old_key, new_key):
        raise KeyRotationError("A chave nova é igual à atual.")
    if _same(hash_key, new_key):
        raise KeyRotationError("A chave nova não pode ser igual à APP_HASH_KEY.")


def _rotate_user(
    repo: KeyRotationRepository, user_id: uuid.UUID, old: FieldCipher, new_key: str
) -> int:
    owner = str(user_id)
    wrapped = new_wrapped_data_key(new_key, owner=owner)
    new = FieldCipher.for_user(new_key, wrapped, owner=owner)
    count = 0
    for column in SEALED_COLUMNS:
        context = f"{column.name}:{user_id}"
        for batch in repo.sealed_batches(column, user_id):
            resealed = [
                (key, new.encrypt_bytes(old.decrypt_bytes(value, context=context), context=context))
                for key, value in batch
            ]
            repo.reseal(column, user_id, resealed)
            count += len(resealed)
    count += _rotate_trash(repo, user_id, old, new)
    repo.set_data_key(user_id, wrapped)
    return count


def _rotate_trash(
    repo: KeyRotationRepository, user_id: uuid.UUID, old: FieldCipher, new: FieldCipher
) -> int:
    """Os campos cifrados dentro das linhas da lixeira (base64 no JSON), no mesmo contexto."""
    count = 0
    for item in repo.trash(user_id):
        rows = deepcopy(item.rows)
        found = 0
        for row in rows:
            for column in SEALED_COLUMNS:
                if column.table.name != row["table"] or row["values"].get(column.column) is None:
                    continue
                context = f"{column.name}:{user_id}"
                value = base64.b64decode(row["values"][column.column])
                sealed = new.encrypt_bytes(
                    old.decrypt_bytes(value, context=context), context=context
                )
                row["values"][column.column] = base64.b64encode(sealed).decode()
                found += 1
        if found:
            repo.save_trash(item, rows)
            count += found
    return count


def rotate_master_key(
    repo: KeyRotationRepository, *, old_key: str, new_key: str, hash_key: str
) -> RotationResult:
    """Cifra de novo, com a chave nova, as DEKs e todos os campos cifrados (ver módulo).
    Confere antes a chave dos HMACs e grava a impressão dela no fim."""
    _check_keys(old_key, new_key, hash_key)
    verify_hash_key(repo, hash_key=hash_key, master_key=old_key)
    rotated = already = values = 0
    for user_id, wrapped in repo.lock_data_keys():
        owner = str(user_id)
        try:
            FieldCipher.for_user(new_key, wrapped, owner=owner)
        except DecryptionError:
            pass
        else:
            already += 1
            continue
        try:
            old = FieldCipher.for_user(old_key, wrapped, owner=owner)
            values += _rotate_user(repo, user_id, old, new_key)
        except DecryptionError:
            # Sem o id nem o valor na mensagem: ela vai para o terminal e para logs.
            raise KeyRotationError(
                "Um valor cifrado não abre nem com a chave atual nem com a nova. Nada foi "
                "alterado: confira a APP_MASTER_KEY."
            ) from None
        rotated += 1
    repo.save_fingerprint(HASH_KEY_CHECK, hash_key_fingerprint(hash_key))
    return RotationResult(rotated=rotated, already=already, values=values)
