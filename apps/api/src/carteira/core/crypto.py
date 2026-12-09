"""Cifra campo a campo (regra security.md): AES-256-GCM com chave por pessoa.

Envelope:
- cada pessoa tem uma chave de dados (DEK) aleatória de 256 bits, gravada **embrulhada**
  (cifrada com AES-GCM pela chave mestra `APP_MASTER_KEY`, que só existe no ambiente);
  o embrulho leva a pessoa no contexto: copiar a DEK para outra linha não abre;
- cada campo é cifrado com a DEK da pessoa, nonce aleatório de 96 bits e um contexto
  (AAD) que amarra o valor à coluna e à pessoa: copiar o valor para outra linha ou outra
  coluna não abre.

Formato: versão (1 byte) + nonce (12) + texto cifrado com a tag (16). Nada de primitiva
própria: só `cryptography` (AEAD, HKDF e HMAC).

`keyed_hash` serve para segredos curtos que só precisam ser comparados (códigos de
recuperação): HMAC-SHA256 com uma chave derivada da chave dos HMACs (HKDF, por
finalidade). Um dump do banco sem essa chave não permite testar os códigos por força bruta.

`Keys` junta as duas chaves do ambiente: a **mestra** (embrulha as DEKs; pode ser trocada
com `admin rotate-master-key`) e a **dos HMACs** (`APP_HASH_KEY`, ou a mestra quando
vazia). Os HMACs não podem ser refeitos sem o valor original, então a chave deles fica
fixa quando a mestra muda.
"""

import base64
import binascii
import os
from dataclasses import dataclass, field
from typing import Self

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_VERSION = b"\x01"
_NONCE_BYTES = 12
_KEY_BYTES = 32
_WRAP_CONTEXT = "carteira:data-key:v1:{owner}"
_HASH_CONTEXT = "carteira:keyed-hash:v1:{purpose}"
_MIN_SEALED = len(_VERSION) + _NONCE_BYTES + 16


@dataclass(frozen=True, slots=True)
class Keys:
    """Chave mestra (embrulho das DEKs) e chave dos HMACs, ambas base64 de 32 bytes."""

    master: str = field(repr=False)
    hashing: str = field(repr=False)


class DecryptionError(Exception):
    """Valor cifrado inválido, adulterado, de outro contexto ou de outra chave."""


def _master_bytes(master_key_b64: str) -> bytes:
    try:
        key = base64.b64decode(master_key_b64, validate=True)
    except (binascii.Error, ValueError):
        raise DecryptionError("Chave mestra inválida.") from None
    if len(key) != _KEY_BYTES:
        raise DecryptionError("Chave mestra inválida.")
    return key


def _master(master_key_b64: str) -> AESGCM:
    return AESGCM(_master_bytes(master_key_b64))


def _wrap_context(owner: str) -> bytes:
    return _WRAP_CONTEXT.format(owner=owner).encode()


def _seal(aead: AESGCM, data: bytes, context: bytes) -> bytes:
    nonce = os.urandom(_NONCE_BYTES)
    return _VERSION + nonce + aead.encrypt(nonce, data, context)


def _open(aead: AESGCM, sealed: bytes, context: bytes) -> bytes:
    if len(sealed) < _MIN_SEALED or sealed[:1] != _VERSION:
        raise DecryptionError("Valor cifrado inválido.")
    nonce, body = sealed[1 : 1 + _NONCE_BYTES], sealed[1 + _NONCE_BYTES :]
    try:
        return aead.decrypt(nonce, body, context)
    except InvalidTag:
        raise DecryptionError("Valor cifrado inválido.") from None


def master_key_ready(master_key_b64: str) -> bool:
    """A chave mestra existe e tem 32 bytes (no local ela pode ficar vazia)."""
    try:
        _master_bytes(master_key_b64)
    except DecryptionError:
        return False
    return True


def new_wrapped_data_key(master_key_b64: str, *, owner: str) -> bytes:
    """Nova DEK aleatória, já embrulhada pela chave mestra (para gravar no banco)."""
    data_key = AESGCM.generate_key(bit_length=256)
    return _seal(_master(master_key_b64), data_key, _wrap_context(owner))


def _purpose_key(master_key_b64: str, purpose: str) -> bytes:
    return HKDF(
        algorithm=hashes.SHA256(),
        length=_KEY_BYTES,
        salt=None,
        info=_HASH_CONTEXT.format(purpose=purpose).encode(),
    ).derive(_master_bytes(master_key_b64))


def keyed_hash(master_key_b64: str, value: str, *, purpose: str) -> str:
    """HMAC-SHA256 (hex) com uma chave derivada da mestra para esta finalidade."""
    return keyed_mac(master_key_b64, value.encode(), purpose=purpose).hex()


def keyed_mac(master_key_b64: str, data: bytes, *, purpose: str) -> bytes:
    """HMAC-SHA256 (32 bytes) de `data` com uma chave derivada da mestra."""
    mac = hmac.HMAC(_purpose_key(master_key_b64, purpose), hashes.SHA256())
    mac.update(data)
    return mac.finalize()


def keyed_mac_matches(master_key_b64: str, data: bytes, tag: bytes, *, purpose: str) -> bool:
    """Confere o HMAC em tempo constante."""
    mac = hmac.HMAC(_purpose_key(master_key_b64, purpose), hashes.SHA256())
    mac.update(data)
    try:
        mac.verify(tag)
    except InvalidSignature:
        return False
    return True


@dataclass(frozen=True, slots=True)
class FieldCipher:
    _aead: AESGCM

    @classmethod
    def for_user(cls, master_key_b64: str, wrapped_key: bytes, *, owner: str) -> Self:
        data_key = _open(_master(master_key_b64), wrapped_key, _wrap_context(owner))
        return cls(AESGCM(data_key))

    def encrypt(self, value: str, *, context: str) -> bytes:
        return _seal(self._aead, value.encode(), context.encode())

    def decrypt(self, sealed: bytes, *, context: str) -> str:
        return _open(self._aead, sealed, context.encode()).decode()

    def encrypt_bytes(self, value: bytes, *, context: str) -> bytes:
        """Para conteúdo binário (comprovantes); mesmo formato de `encrypt`."""
        return _seal(self._aead, value, context.encode())

    def decrypt_bytes(self, sealed: bytes, *, context: str) -> bytes:
        return _open(self._aead, sealed, context.encode())
