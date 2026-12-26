"""Assinatura (VAPID) e lista fechada de servidores dos avisos no celular."""

import base64
import json
from datetime import UTC, datetime

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from carteira.core import web_push

KEY = base64.b64encode(b"h" * 32).decode()
ENDPOINT = "https://fcm.googleapis.com/fcm/send/abc:DEF_123"


def _raw(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def test_the_signature_opens_with_the_public_key_and_names_only_the_server() -> None:
    now = datetime(2026, 12, 26, 12, tzinfo=UTC)
    header = web_push.authorization(KEY, ENDPOINT, now)

    token, key = header.removeprefix("vapid t=").split(", k=")
    assert key == web_push.public_key(KEY)
    signed, signature = token.rsplit(".", 1)
    raw = _raw(signature)
    assert len(raw) == 64
    point = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _raw(key))
    point.verify(
        encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big")),
        signed.encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    claims = json.loads(_raw(signed.split(".")[1]))
    assert claims["aud"] == "https://fcm.googleapis.com"
    assert 0 < claims["exp"] - now.timestamp() <= 24 * 3600


def test_the_key_is_stable_and_changes_with_the_server_key() -> None:
    other = base64.b64encode(b"x" * 32).decode()
    assert web_push.public_key(KEY) == web_push.public_key(KEY)
    assert web_push.public_key(KEY) != web_push.public_key(other)
    assert len(_raw(web_push.public_key(KEY))) == 65


@pytest.mark.parametrize(
    "url",
    [
        ENDPOINT,
        "https://web.push.apple.com/QKx",
        "https://updates.push.services.mozilla.com/wpush/v2/gAAA",
        "https://wns2-bl2p.notify.windows.com/w/?token=BQ",
    ],
)
def test_the_browser_servers_are_accepted(url: str) -> None:
    assert web_push.valid_endpoint(url)


@pytest.mark.parametrize(
    "url",
    [
        "http://fcm.googleapis.com/x",
        "https://localhost/x",
        "https://169.254.169.254/latest",
        "https://fcm.googleapis.com.evil.com/x",
        "https://evilpush.apple.com/x",
        "https://fcm.googleapis.com@evil.com/x",
        "https://evil.com\\@fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
        "https://fcm.googleapis.com:abc/x",
        "https://fcm.googleapis.com/x y",
        "https://fcm.googleapis.com/" + "a" * 1000,
        "",
    ],
)
def test_any_other_address_is_refused(url: str) -> None:
    assert not web_push.valid_endpoint(url)
