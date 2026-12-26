"""Avisos no celular pelo padrão Web Push: quem assina o pedido e para onde ele pode ir.

O aviso sai **sem conteúdo** (RFC 8030): o servidor do fabricante (Google, Apple, Mozilla ou
Microsoft) só fica sabendo que houve um aviso. O texto, o aparelho busca aqui, com a sessão.

- **Assinatura** (VAPID, RFC 8292): JWT ES256 com uma chave P-256 derivada da chave dos HMACs
  (`Keys.hashing`), que não muda na troca da mestra. Nada novo no `.env`; trocar aquela chave
  só obriga a ligar os avisos de novo.
- **Destino:** o endereço vem do navegador da pessoa, então só vale https num servidor da
  lista fechada `PUSH_HOSTS`: sem ela, o app faria pedidos para onde mandassem (SSRF).
"""

import base64
import json
from datetime import datetime, timedelta
from functools import lru_cache
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

MAX_ENDPOINT = 1000
PUSH_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com")
PUSH_SUFFIXES = (".push.apple.com", ".notify.windows.com")
# Contato exigido pela RFC. Neutro: não leva o nome nem o e-mail de ninguém.
_SUBJECT = "mailto:carteira@example.com"
_VALID_FOR = timedelta(hours=12)  # o máximo da RFC é 24 h
_CONTEXT = b"carteira:web-push:v1"
_P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


@lru_cache(maxsize=2)
def _private_key(hash_key_b64: str) -> ec.EllipticCurvePrivateKey:
    # 48 bytes para uma ordem de 32: o resto da divisão não favorece número nenhum
    # (FIPS 186-5, A.2.1).
    seed = HKDF(algorithm=hashes.SHA256(), length=48, salt=None, info=_CONTEXT).derive(
        base64.b64decode(hash_key_b64, validate=True)
    )
    return ec.derive_private_key(
        int.from_bytes(seed, "big") % (_P256_ORDER - 1) + 1, ec.SECP256R1()
    )


def public_key(hash_key_b64: str) -> str:
    """A chave que o navegador recebe ao ligar os avisos (ponto sem compressão, base64url)."""
    return _b64(
        _private_key(hash_key_b64)
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )


def valid_endpoint(url: str) -> bool:
    if len(url) > MAX_ENDPOINT or not url.isascii() or any(c.isspace() for c in url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = parts.hostname or ""
    return (
        parts.scheme == "https"
        and port in {None, 443}
        and "@" not in parts.netloc
        and "\\" not in url
        and (host in PUSH_HOSTS or host.endswith(PUSH_SUFFIXES))
    )


def authorization(hash_key_b64: str, endpoint: str, now: datetime) -> str:
    """Cabeçalho `Authorization` do pedido, válido só para o servidor de `endpoint`."""
    parts = urlsplit(endpoint)
    claims = {
        "aud": f"https://{parts.hostname}",
        "exp": int((now + _VALID_FOR).timestamp()),
        "sub": _SUBJECT,
    }
    head = _b64(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
    signed = f"{head}.{_b64(json.dumps(claims).encode())}"
    r, s = decode_dss_signature(
        _private_key(hash_key_b64).sign(signed.encode(), ec.ECDSA(hashes.SHA256()))
    )
    token = f"{signed}.{_b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
    return f"vapid t={token}, k={public_key(hash_key_b64)}"
