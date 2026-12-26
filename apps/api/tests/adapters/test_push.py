"""Entrega do aviso: pedido sem corpo e o que cada resposta quer dizer."""

import base64

import httpx
import pytest

from carteira.adapters.push import Delivery, WebPushSender

KEY = base64.b64encode(b"h" * 32).decode()
ENDPOINT = "https://fcm.googleapis.com/fcm/send/secret-address"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (201, Delivery.SENT),
        (404, Delivery.GONE),
        (410, Delivery.GONE),
        (302, Delivery.FAILED),
        (403, Delivery.FAILED),
        (500, Delivery.FAILED),
    ],
)
def test_each_answer(status: int, expected: Delivery) -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, headers={"location": "http://127.0.0.1/"})

    sender = WebPushSender(KEY, httpx.Client(transport=httpx.MockTransport(answer)))

    assert sender.send(ENDPOINT) is expected
    assert len(seen) == 1
    assert seen[0].content == b""
    assert seen[0].headers["authorization"].startswith("vapid t=")


def test_no_network_is_a_failure_and_the_log_hides_the_address(
    caplog: pytest.LogCaptureFixture,
) -> None:
    def broken(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("secret-address")

    sender = WebPushSender(KEY, httpx.Client(transport=httpx.MockTransport(broken)))

    assert sender.send(ENDPOINT) is Delivery.FAILED
    assert "secret-address" not in caplog.text


def test_an_address_outside_the_list_never_gets_a_request() -> None:
    def never(_request: httpx.Request) -> httpx.Response:
        raise AssertionError("não devia pedir nada")

    sender = WebPushSender(KEY, httpx.Client(transport=httpx.MockTransport(never)))

    assert sender.send("https://127.0.0.1/x") is Delivery.GONE
